.PHONY: install test dev openapi clean

install:
	pip install -r requirements.txt

test:
	python -m pytest -q

dev:
	DATABASE_URL=sqlite:///./sd_items.db python -m uvicorn sd.main:app --reload --port 8022

openapi:
	python scripts/export_openapi.py

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ *.db
