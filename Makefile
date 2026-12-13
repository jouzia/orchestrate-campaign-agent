.PHONY: run evaluate test validate clean

PYTHON ?= python3

run:
	$(PYTHON) code/main.py

evaluate:
	$(PYTHON) code/evaluation/main.py

test:
	$(PYTHON) -m unittest discover -s tests -v

validate: test
	@test -d dataset || (echo "Missing ./dataset. See DATASET_NOTICE.md for official-source setup." && exit 2)
	$(MAKE) run
	$(MAKE) evaluate

clean:
	find code tests -type d -name __pycache__ -prune -exec rm -rf {} +
	find code tests -type f -name '*.pyc' -delete
