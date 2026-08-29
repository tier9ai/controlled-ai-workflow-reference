.PHONY: demo test check

demo:
	PYTHONPATH=src python3 -m tier9_workflow.cli \
		--request examples/request-safe.json \
		--approval examples/approval-approved.json \
		--pretty

test:
	PYTHONPATH=src python3 -m unittest discover -s tests -v

check:
	python3 -m compileall -q src tests
	PYTHONPATH=src python3 -m unittest discover -s tests -v

