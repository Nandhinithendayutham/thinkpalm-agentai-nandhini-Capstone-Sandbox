.PHONY: setup ui analyze demo test lint

setup:
	python -m venv .venv && . .venv/bin/activate && pip install -r requirements.txt && cp -n .env.example .env || true

ui:
	streamlit run ui/app.py

analyze:
	taas analyze requirements/login_prd.docx

demo:
	taas demo requirements/login_prd.docx --runs 2

test:
	pytest

lint:
	ruff check src tests ui requirements
