.PHONY: setup fmt lint test train sweep mlflow clean

setup:
	uv sync
	uv run pre-commit install

fmt:
	uv run ruff format .

lint:
	uv run ruff check . --fix

test:
	uv run pytest

train:
	uv run python scripts/train.py module=$(MODULE) $(ARGS)

sweep:
	uv run python scripts/train.py -m module=$(MODULE) $(ARGS)

clean:
	rm -rf outputs multirun wandb .ruff_cache .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
