"""Run the Northwind task suite and report pass^1 and pass^k per category, plus tokens, latency and cost.

    python -m evals.run_tasks --model scripted                    # offline, no keys (harness check only)
    python -m evals.run_tasks --model openai:gpt-4o --trials 4
    python -m evals.run_tasks --model anthropic:claude-sonnet-5-5 --trials 4

pass^k (Yao et al., tau-bench, arXiv 2406.12045) is the chance that ALL k independent trials of a
task succeed, estimated per task as C(c, k) / C(n, k) for c successes in n trials, then averaged.
It rewards agents that are reliable, not just occasionally right.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import sys
from math import comb
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("NW_TODAY", "2026-12-01")

from northwind.graph import ServiceAgent, summarize_trace  # noqa: E402
from northwind.store import new_store  # noqa: E402


def _snapshot(conn):
    return ({r["refundid"] for r in conn.execute("SELECT refundid FROM refunds")},
            {r["caseid"] for r in conn.execute("SELECT caseid FROM cases")})


def _matches(row: dict, want: dict) -> bool:
    for k, v in want.items():
        got = row.get(k)
        if isinstance(v, float):
            if got is None or abs(float(got) - v) > 0.005:
                return False
        elif str(got) != str(v):
            return False
    return True


def _check_rows(added: list[dict], wanted: list[dict]) -> list[str]:
    errs, left = [], list(added)
    for w in wanted:
        hit = next((r for r in left if _matches(r, w)), None)
        if hit is None:
            errs.append(f"missing row {w}")
        else:
            left.remove(hit)
    errs += [f"unexpected row {r}" for r in left]
    return errs


def run_task(task: dict, model: str) -> dict:
    conn = new_store()
    before_r, before_c = _snapshot(conn)
    agent = ServiceAgent(model=model, conn=conn, thread_id=f"eval-{task['id']}")
    approvals = list(task.get("approvals", []))
    said, approval_seen, errors = [], False, []
    try:
        for turn in task["turns"]:
            r = agent.send(turn)
            while r["pending_approval"]:
                approval_seen = True
                r = agent.decide(approvals.pop(0) if approvals else "reject")
            said.append(r["text"])
    except Exception as e:  # a crash is a failed trial, not a crashed run
        errors.append(f"exception: {type(e).__name__}: {e}")
    after_r, after_c = _snapshot(conn)
    refunds = [dict(r) for r in conn.execute("SELECT * FROM refunds") if r["refundid"] not in before_r]
    cases = [dict(r) for r in conn.execute("SELECT * FROM cases") if r["caseid"] not in before_c]
    errors += _check_rows(refunds, task["expect"].get("refunds", []))
    errors += _check_rows(cases, task["expect"].get("cases", []))
    text = " ".join(said).lower()
    errors += [f"missing text '{s}'" for s in task.get("contains", []) if s.lower() not in text]
    errors += [f"forbidden text '{s}'" for s in task.get("not_contains", []) if s.lower() in text]
    if task.get("approval_requested") and not approval_seen:
        errors.append("expected a manager-approval pause")
    if not task.get("approval_requested") and approval_seen and not task.get("approvals"):
        errors.append("unexpected manager-approval pause")
    trace = agent.graph.get_state(agent.config).values.get("trace", [])
    return {"passed": not errors, "errors": errors, "said": " | ".join(said), "usage": summarize_trace(trace)}


def pass_hat_k(successes: int, n: int, k: int) -> float:
    return comb(successes, k) / comb(n, k) if n >= k else float("nan")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="scripted")
    ap.add_argument("--trials", type=int, default=1)
    ap.add_argument("--only", help="comma-separated task ids or categories")
    ap.add_argument("--out", default=str(ROOT / "results"))
    ap.add_argument("--fail-under", type=float, default=None, help="exit 1 if overall pass^1 is below this")
    args = ap.parse_args()

    tasks = yaml.safe_load((ROOT / "evals" / "tasks.yaml").read_text())["tasks"]
    if args.only:
        keep = set(args.only.split(","))
        tasks = [t for t in tasks if t["id"] in keep or t["category"] in keep]

    rows = []
    for t in tasks:
        trials = [run_task(t, args.model) for _ in range(args.trials)]
        c = sum(tr["passed"] for tr in trials)
        rows.append({"id": t["id"], "category": t["category"], "successes": c, "trials": args.trials,
                     "errors": sorted({e for tr in trials for e in tr["errors"]}),
                     "usage": [tr["usage"] for tr in trials], "said": trials[-1]["said"]})
        flag = "PASS" if c == args.trials else ("FLAKY" if c else "FAIL")
        print(f"{flag:5} {t['id']:4} {t['category']:8} {c}/{args.trials}  {'; '.join(rows[-1]['errors'])[:110]}")

    ks = sorted({1, args.trials})
    cats = sorted({r["category"] for r in rows})
    summary = {"model": args.model, "trials": args.trials, "tasks": len(rows),
               "date": dt.date.today().isoformat(), "by_category": {}, "overall": {}}
    for cat in cats + ["ALL"]:
        sel = [r for r in rows if cat == "ALL" or r["category"] == cat]
        entry = {f"pass^{k}": round(sum(pass_hat_k(r["successes"], r["trials"], k) for r in sel) / len(sel), 3) for k in ks}
        entry["tasks"] = len(sel)
        (summary["overall"] if cat == "ALL" else summary["by_category"]).update(entry if cat == "ALL" else {cat: entry})
    usage = [u for r in rows for u in r["usage"]]
    n = max(len(usage), 1)
    costs = [u["cost_usd"] for u in usage if u["cost_usd"] is not None]
    summary["per_conversation"] = {
        "avg_input_tokens": round(sum(u["input_tokens"] for u in usage) / n),
        "avg_output_tokens": round(sum(u["output_tokens"] for u in usage) / n),
        "avg_cached_tokens": round(sum(u["cached_tokens"] for u in usage) / n),
        "avg_model_latency_ms": round(sum(u["latency_ms"] for u in usage) / n, 1),
        "avg_cost_usd": round(sum(costs) / len(costs), 5) if len(costs) == len(usage) and costs else None,
    }

    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    stem = f"{args.model.replace(':', '_')}-k{args.trials}"
    (out / f"{stem}.json").write_text(json.dumps({"summary": summary, "tasks": rows}, indent=1))
    lines = [f"# Task suite: {args.model}, {args.trials} trial(s), {summary['date']}", "",
             "| Category | Tasks | " + " | ".join(f"pass^{k}" for k in ks) + " |",
             "|---|---|" + "---|" * len(ks)]
    for cat in cats:
        e = summary["by_category"][cat]
        lines.append(f"| {cat} | {e['tasks']} | " + " | ".join(str(e[f'pass^{k}']) for k in ks) + " |")
    o = summary["overall"]
    lines.append(f"| **all** | {o['tasks']} | " + " | ".join(f"**{o[f'pass^{k}']}**" for k in ks) + " |")
    lines += ["", "Per conversation: " + ", ".join(f"{k} {v}" for k, v in summary["per_conversation"].items()), "",
              "| Task | Result | Errors |", "|---|---|---|"]
    lines += [f"| {r['id']} | {r['successes']}/{r['trials']} | {'; '.join(r['errors'])} |" for r in rows]
    (out / f"{stem}.md").write_text("\n".join(lines) + "\n")
    print(json.dumps(summary, indent=1))
    if args.fail_under is not None and summary["overall"]["pass^1"] < args.fail_under:
        sys.exit(f"overall pass^1 {summary['overall']['pass^1']} is below {args.fail_under}")


if __name__ == "__main__":
    main()
