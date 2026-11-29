.PHONY: install test dev clean

install:
	pip install -r requirements.txt

test:
	python -m pytest -q

dev:
	DATABASE_URL=sqlite:///./academy.db python -m uvicorn academy.main:app --reload --port 8023

clean:
	rm -rf .pytest_cache __pycache__ */__pycache__ *.db
