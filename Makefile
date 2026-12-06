.PHONY: doctor start verify stop test
PYTHON ?= python3
doctor:
	$(PYTHON) scripts/lab.py doctor
start:
	$(PYTHON) scripts/lab.py start
verify:
	$(PYTHON) scripts/verify.py
stop:
	$(PYTHON) scripts/lab.py stop
test:
	$(PYTHON) -m pytest -q
