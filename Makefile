PYTHON ?= .venv/bin/python
PIP ?= .venv/bin/pip

.PHONY: setup run export-onnx test smoke docker-up docker-down

setup:
	bash setup.sh

run:
	$(PYTHON) main.py

export-onnx:
	$(PIP) install onnx && $(PYTHON) eval/ner_diagnosis/export_onnx.py

test:
	$(PYTHON) -m pytest tests/test_privacy_static.py tests/test_security_smoke.py tests/test_bugfix_regressions.py tests/test_audit_concurrency.py -v

smoke:
	$(PYTHON) -m pytest tests/test_security_smoke.py -v

docker-up:
	docker compose up --build

docker-down:
	docker compose down
