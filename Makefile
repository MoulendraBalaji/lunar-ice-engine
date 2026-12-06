PYTHON ?= .venv/Scripts/python.exe
PYTEST ?= $(PYTHON) -m pytest

.PHONY: fetch-data selftest test lint typecheck report frontend-build

fetch-data:
	$(PYTHON) scripts/fetch_real_data.py --all-default

selftest:
	$(PYTHON) scripts/fetch_real_data.py --selftest

test:
	cd backend && ../$(PYTEST) tests -v --cov=app --cov-report=term-missing

lint:
	$(PYTHON) -m ruff check backend scripts

typecheck:
	cd backend && ../$(PYTHON) -m mypy app

report:
	$(PYTHON) scripts/generate_report.py

frontend-build:
	cd frontend && npm run build
