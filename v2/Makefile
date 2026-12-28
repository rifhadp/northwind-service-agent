.PHONY: install test eval eval-openai eval-anthropic ui index
install: ; pip install -r requirements.txt
test: ; python -m pytest -q tests
eval: ; python -m evals.run_tasks --model scripted
eval-openai: ; python -m evals.run_tasks --model openai:$${NW_OPENAI_MODEL:-gpt-4o} --trials 4
eval-anthropic: ; python -m evals.run_tasks --model anthropic:$${NW_ANTHROPIC_MODEL:-claude-sonnet-5-5} --trials 4
ui: ; streamlit run app/ui.py
index: ; python -m northwind.retrieval --index
