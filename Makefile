PYTHON ?= .venv/bin/python

.PHONY: help test run-normal run-incident run-all sumo-export clean

help:
	@echo "Targets:"
	@echo "  make run-normal    Run normal-day calibration & forecast verification"
	@echo "  make run-incident  Run incident lane-closure validation & forecast verification"
	@echo "  make run-all       Run both scenarios and refresh reports/charts"
	@echo "  make sumo-export   Export SUMO network, 15-min routes, and closure XML"
	@echo "  make test          Run pytest suite"

run-normal:
	$(PYTHON) -m src.cli run --config configs/normal_day.toml

run-incident:
	$(PYTHON) -m src.cli run --config configs/incident_closure.toml

run-all: run-normal run-incident

sumo-export:
	$(PYTHON) -m src.cli export-sumo --config configs/incident_closure.toml

test:
	$(PYTHON) -m pytest -v

clean:
	rm -rf outputs/normal_day outputs/incident_closure .pytest_cache
