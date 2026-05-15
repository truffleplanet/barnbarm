.PHONY: setup fmt lint test train sweep mlflow clean \
	golden-manifest golden-baseline golden-sweep regression regression-enforce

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

# ---- WS6 eval / regression -----------------------------------------------
# Build (or rebuild) the golden utterance manifest. Deterministic, seeded.
golden-manifest:
	uv run python scripts/build_golden_manifest.py

# Baseline metrics on the full golden set using *current* defaults
# (DEFAULT_MIN_POSTERIOR, surface_policy=l1_only). Writes
# AI/data/golden/baseline_report.json.
golden-baseline:
	CUDA_VISIBLE_DEVICES=$${CUDA_VISIBLE_DEVICES:-3} \
		uv run python scripts/run_golden_baseline.py

# Threshold × surface_policy sweep on cached logits. Forward pass runs
# once per utterance; sweep cells reuse the cache. Writes
# AI/docs/threshold-sweep-report.md and AI/data/golden/sweep_report.json.
golden-sweep:
	CUDA_VISIBLE_DEVICES=$${CUDA_VISIBLE_DEVICES:-3} \
		uv run python scripts/sweep_thresholds.py

# Per-PR regression canary (20 utterances). Record-only by default — pass
# `--enforce` to fail on gate regression.
regression:
	CUDA_VISIBLE_DEVICES=$${CUDA_VISIBLE_DEVICES:-3} \
		uv run python scripts/regression_check.py

# Post-WS1/WS3 mode: every gate active. Exits non-zero on any failure.
regression-enforce:
	CUDA_VISIBLE_DEVICES=$${CUDA_VISIBLE_DEVICES:-3} \
		uv run python scripts/regression_check.py --enforce

clean:
	rm -rf outputs multirun wandb .ruff_cache .pytest_cache
	find . -type d -name __pycache__ -exec rm -rf {} +
