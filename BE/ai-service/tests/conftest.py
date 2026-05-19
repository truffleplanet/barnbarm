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
# Track K: whisper STT 가 별도 Pod 으로 분리됐고, 모듈 import 시
# settings 가 캐시되므로 미설정이면 다른 테스트의 settings 로딩 시점에
# 라우팅 부재 경고가 발생. 단위 테스트 기본은 mock URL 로 채워주고,
# 라우팅 검증이 필요한 테스트만 env 토글로 재로딩한다.
os.environ.setdefault("WHISPER_WORKER_URL", "https://pod.example.runpod.net")
