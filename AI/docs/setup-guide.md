## Prerequisites
- NVIDIA driver
- Python 3.11 (pyenv or system)
- git

### 1. Install uv

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### 2. Clone & sync

```bash
git clone <repo-url>
cd S14P31A302/AI
uv sync
uv run pre-commit install
```

### 3. W&B login

Set the team API key on the machine once:

```bash
export WANDB_API_KEY=<key>
# or: uv run wandb login
```

### 4. Run an experiment

```bash
uv run python scripts/train.py module=asr model=<variant>
```


example:

```bash
uv run python scripts/train.py -m module=asr model=a,b lr=1e-4,3e-4
```

## Updating

```bash
git pull
uv sync   # picks up dependency changes
```
