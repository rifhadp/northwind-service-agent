"""End-to-end call pipeline: audio -> Azure AI Speech transcript -> call-driver
classification -> data/calls.json (the file the dashboard reads).

Run (needs AZURE_SPEECH_KEY/REGION + a model key):
    python -m speech.pipeline
"""
import json
import os
import sys
from pathlib import Path

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from speech.transcribe import transcribe
from speech.classify import classify

SAMPLES = Path(__file__).parent / "samples"
OUT = Path(__file__).parent.parent / "data" / "calls.json"


def process(model_name: str = "gpt-4o") -> list:
    rows = []
    for wav in sorted(SAMPLES.glob("*.wav")):
        t = transcribe(str(wav))
        c = classify(t["transcript"], model_name=model_name)
        rows.append({
            "call_id": wav.stem,
            "audio": f"speech/samples/{wav.name}",
            "duration_sec": t["duration_sec"],
            "transcript": t["transcript"],
            "driver": c["driver"],
            "confidence": c["confidence"],
            "sentiment": c.get("sentiment", "neutral"),
            "summary": c.get("summary", ""),
            "provider": t["provider"],
            "model": model_name,
        })
    return rows


if __name__ == "__main__":
    rows = process(os.environ.get("MODEL_NAME", "gpt-4o"))
    OUT.write_text(json.dumps(rows, indent=2))
    print(f"Wrote {len(rows)} calls to {OUT}")
