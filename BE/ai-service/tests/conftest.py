"""ai-service 테스트 공통 설정.

WS4가 추가한 ``app.kafka.consumer._normalize_speech_result``와
``_resolve_schema_version`` 등이 import time에 ``app.config.settings``를
빨아들이므로, .env 미설정 환경에서도 테스트가 import할 수 있도록 더미
환경 변수를 prepare한다.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

# 프로젝트 루트(BE/ai-service)를 sys.path에 추가하여 `app.*` import 가능하게.
ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

# config가 환경 변수에 의존하므로 미설정값 보충(app.config.settings의 alias 기준).
os.environ.setdefault("LOCAL_KAFKA_BOOTSTRAP_SERVERS", "localhost:9092")
os.environ.setdefault("LOCAL_REDIS_HOST", "localhost")
os.environ.setdefault("LOCAL_REDIS_PORT", "6379")
os.environ.setdefault("REDIS_TTL_SECONDS", "60")
os.environ.setdefault("GOOGLE_API_KEY", "test")
