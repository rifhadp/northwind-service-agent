.PHONY: seed run evals up down
up:            ## start Postgres (pgvector) in the background
	docker compose up -d db
seed:          ## create tables and embed the catalog into pgvector
	python -m data.load_northwind
run:           ## start the Streamlit UI
	streamlit run app/ui.py
evals:         ## run the promptfoo eval suite
	cd evals && promptfoo eval
down:
	docker compose down
