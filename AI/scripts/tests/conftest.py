"""Make ``scripts/`` importable for the WS6 eval-tooling tests.

Pytest discovers this conftest first, so ``from eval_golden import ...``
resolves without needing an editable install of the scripts directory.
"""

from __future__ import annotations

import sys
from pathlib import Path

SCRIPTS_DIR = Path(__file__).resolve().parents[1]
if str(SCRIPTS_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPTS_DIR))
