# Whisper STT — Kafka transport 전환 (Track Q)

날짜: 2026-05-19
관련 트랙: Track K (HTTP/WS 도입) — 본 트랙은 그 path 를 **Kafka 기반**으로 영구 전환.
선행 문서: [AI/docs/whisper-runpod-pod-architecture-2026-05-19.md](./whisper-runpod-pod-architecture-2026-05-19.md)

## 결정

`BE/whisper-worker` 의 transport 를 **HTTP+WebSocket → Kafka** 로 영구 전환한다.

* ai-service 는 Track K 도입했던 ``WHISPER_WORKER_URL`` 의존을 모두 제거한다.
* worker 는 `whisper_request` 토픽을 consume → 추론 → `whisper_response` 토픽으로 publish.
* speech-worker / conversation-worker 와 동일한 transport pattern.

### Track K 와의 차이

| 항목 | Track K (HTTP/WS) | Track Q (Kafka, 본 작업) |
|---|---|---|
| ai-service → worker | `httpx.AsyncClient` POST `/v1/transcribe` | aiokafka producer → `whisper_request` |
| worker → ai-service | HTTP 200 응답 body | aiokafka producer → `whisper_response` |
| Pod inbound port | RunPod proxy `8004/http` (public URL 노출) | 없음 (Kafka outbound 만) |
| 라우팅 갱신 | RunPod Pod ID 변경 시마다 `WHISPER_WORKER_URL` rewrite + ai-service 재시작 | 무관 (Kafka broker 만 도달하면 됨) |
| Failure 모드 | 5xx / network → 재시도 → `WhisperWorkerError` | publish 실패 / 응답 timeout / `error` 페이로드 → `WhisperWorkerError` |
| Pod down 영향 | URL 도달 불가 → 즉시 503 | 메시지는 Kafka 에 쌓이고 Pod 재기동 시 자동 소진 (단, ai-service polling 측은 timeout) |

운영 동기: RunPod Pod 은 야간 자동 stop / 운영 시간 외 재생성 시 **Pod ID 가 매번 바뀐다**. Track K 의 URL 기반 라우팅은 매 회 ai-service `.env` 를 갱신 + 재시작이 필요했고, Jenkins 가 develop merge 시 자동으로 두 시스템 (ai-service + RunPod Pod) 을 동기 회전시키지 못해 운영 부담이 컸다. Kafka 로 가면 worker 가 어떤 Pod 에서 떠도 broker 가 정해진 토픽만 consume / publish 하므로 URL 갱신 자체가 사라진다.

## 아키텍처

```
Browser → api-gateway → ai-service (EC2 / Python 3.12)
                           │  publish whisper_request
                           ▼
                       Kafka (GCP)
                           │  consume
                           ▼
              whisper-worker Pod (RunPod L4)
                  transformers.WhisperForConditionalGeneration
                  + PyTorch CUDA / torchaudio
                           │  publish whisper_response
                           ▼
                       Kafka (GCP)
                           │  consume → in-memory cache (jobId keyed)
                           ▼
                       ai-service polling (asyncio.Event)
```

* whisper-worker 도 speech / conversation 워커와 동일하게 **outbound Kafka 만 사용**. RunPod proxy port (8004) 노출은 제거.
* ai-service 는 `transcribe()` 한 번 호출에 대해 `jobId` 를 발급하고 그 jobId 의 `asyncio.Event` 를 `await` — `whisper_response` consumer 가 매칭되는 jobId 의 페이로드를 받으면 event 를 set.
* 응답 cache 는 in-process dict (`whisper_service._pending_responses`). 호출자가 깨어나 결과를 회수하면 dict 에서 제거.
* timeout 은 `WHISPER_WORKER_TIMEOUT_S` (기본 30초). 초과 시 `WhisperWorkerError` raise → 회화 라우터가 `STT_UNAVAILABLE / 503` 으로 변환 (silent 빈 문자열 반환 금지 — 트랙 K 약속 보존).

## Kafka 토픽

| 토픽 | producer | consumer | payload schema |
|---|---|---|---|
| `whisper_request` | ai-service `app.kafka.producer.publish` | whisper-worker `transports.kafka_worker` | `bareun_common.WhisperRequest` |
| `whisper_response` | whisper-worker `app.kafka.producer.publish` | ai-service `app.kafka.consumer._handle_whisper_message` | `bareun_common.WhisperResponse` |

### 페이로드 (`bareun_common.WhisperRequest`)

```jsonc
{
  "jobId": "uuid-v4",
  "requestId": "rid-...",        // contextvar 에서 자동 스탬프
  "sessionId": 12,                 // 회화 세션 id, optional
  "audio": "base64-encoded-bytes", // PCM/WAV — speech-worker 와 같은 wire
  "language": "ko",
  "beamSize": 1,
  "returnSegments": false,
  "prompt": null
}
```

audio 는 base64 inline. 운영 broker 가 이미 large message 허용 중 (speech-worker 가 같은 패턴으로 동작). 일반 발화 30초 이하 = ~1.3 MB.

### 페이로드 (`bareun_common.WhisperResponse`)

```jsonc
{
  "jobId": "uuid-v4",
  "requestId": "rid-...",
  "text": "안녕하세요",
  "language": "ko",
  "duration": 1.5,
  "model": "openai/whisper-small",
  "segments": [{"start": 0.0, "end": 1.5, "text": "안녕하세요"}],
  "error": null
}
```

오류 응답은 `text=""` + `error` 채워서. ai-service 는 `error` non-None 을 보고 `WhisperWorkerError` raise.

## 변경 요약 — 영향 받는 파일

### AI/packages/common
- `src/bareun_common/schemas.py` — `WhisperRequest` / `WhisperResponse` / `WhisperSegment` 신규.
- `src/bareun_common/__init__.py` — 신규 export.
- `tests/test_whisper_schemas.py` (신규) — 스키마 회귀.

### BE/whisper-worker
- `app/main.py` — lifespan 에서 Kafka consumer task 시작. FastAPI 는 `/actuator/*` + `/metrics` 만 유지.
- `app/transports/kafka_worker.py` (신규) — speech-worker copy + transcribe core 호출.
- `app/kafka/producer.py` (신규) — AIOKafkaProducer singleton.
- `app/config/settings.py` — Kafka topic / group / bootstrap 신설. WS 관련 (`ws_max_audio_seconds`, `ws_first_chunk_timeout_s`) 제거.
- `app/api/` (제거) — POST `/v1/transcribe`, WS `/v1/transcribe-ws` 삭제.
- `pyproject.toml` — `aiokafka>=0.12` 추가, `websockets` / `python-multipart` 제거. version → `0.2.0`.
- `Dockerfile` — `EXPOSE 8004` 는 healthcheck/metrics probe 만 (주석 update).
- `tests/test_settings.py` — Kafka 설정 단위. WS knob 테스트 제거.
- `tests/test_kafka_worker.py` (신규) — handler 단위 (happy / 모델 에러 / decode 에러 / 누락 audio / timeout 미커버).
- `tests/test_transcribe_endpoint.py` (제거) — HTTP endpoint 제거에 따른 정리.

### BE/ai-service
- `app/services/whisper_service.py` — httpx HTTP 클라이언트 → Kafka producer + polling 으로 전면 재작성. `_pending_responses` / `_pending_events` in-memory cache. 인터페이스 (`transcribe(bytes) -> str` + `WhisperWorkerError`) 보존.
- `app/kafka/consumer.py` — `consume_whisper_responses` + `_handle_whisper_message` 추가.
- `app/kafka/topics.py` — `whisper_request` / `whisper_response` 추가.
- `app/main.py` — lifespan 에서 `_get_whisper_model` / `ping_worker` 호출 제거. `consume_whisper_responses` 태스크 추가.
- `app/config/settings.py` — `whisper_worker_url`, `whisper_worker_ws_url`, `whisper_worker_retries` 제거. `whisper_worker_timeout_s` / `whisper_language` / `whisper_beam_size` 유지.
- `app/api/routes/conversation_router.py` — 변경 없음 (호출 인터페이스 동일).
- `tests/conftest.py` — `WHISPER_WORKER_URL` 더미 설정 제거.
- `tests/test_whisper_client.py` — HTTP/WS 회귀 → Kafka publisher + polling 회귀로 전면 재작성.
- `tests/test_whisper_consumer.py` (신규) — `_handle_whisper_message` 단위.

### Infra/runpod
- `deploy.py` — `_build_pod_env` 의 whisper 분기에 `KAFKA_BOOTSTRAP_SERVERS` 필수화. `_resolve_pod_ports` 가 whisper Pod 에 대해 `""` 반환 (8004/http expose 제거).
- `tests/test_deploy_pod_envs.py` — whisper Pod 의 env / ports 테스트를 Kafka 기준으로 갱신.
- `README.md` — 세 Pod 표 / 명령 예시에 Kafka transport 반영.

### Jenkins
- `Jenkinsfile` — `CD - Build & Deploy (whisper-worker)` stage 주석 update (HTTP/WS → Kafka, 디스크 30GB).

## 운영 마이그레이션 절차

1. **Develop merge 직후 — RunPod Pod 회전 자동**
   - Jenkins `CD - Build & Deploy (whisper-worker)` stage 가 새 이미지 빌드 + push + RunPod Pod rotate.
   - deploy.py 가 `KAFKA_BOOTSTRAP_SERVERS` 를 Pod env 로 주입 (deploy_env_runpod 의 공통 값).
2. **EC2 main_api `.env` 청소 — 운영 1 회 작업**
   - 다음 env 항목들을 `Infra/main_api/.env` 에서 제거 (사용 안 됨, 안 빼도 무해하지만 confusing):
     - `WHISPER_WORKER_URL`
     - `WHISPER_WORKER_WS_URL`
     - `WHISPER_WORKER_RETRIES`
   - 보존:
     - `WHISPER_WORKER_TIMEOUT_S` (기본 30 — Kafka 응답 timeout)
     - `WHISPER_LANGUAGE`, `WHISPER_BEAM_SIZE`
   - `docker compose up -d --force-recreate` 로 ai-service 재시작.
3. **`deploy_env_runpod` 파일 credential 청소 — 운영 1 회 작업**
   - 다음 env 항목들이 들어 있다면 제거 (whisper-worker stage 가 더 이상 읽지 않음):
     - `WHISPER_WORKER_URL` (있다면)
   - 추가 / 확인 필요:
     - `KAFKA_BOOTSTRAP_SERVERS` (speech / conversation 과 공유 — 이미 존재할 것).
4. **모니터링 — 첫 회화 호출 후 30 분**
   - Prometheus `whisper_transcribe_failures_total{reason="timeout"}` 와 `whisper_transcribe_failures_total{reason="publish"}` 를 관찰. 0 이어야 정상.
   - whisper-worker Pod 로그에서 `whisper_request received` / `whisper_request handled status=ok` 가 짝지어 흐르는지 확인.

## 회귀 영향

- whisper-worker: HTTP/WS 단위 테스트 삭제 + Kafka 단위 테스트 신규. 모델 로드 / device resolver / 세그먼트 파서 테스트는 그대로 유지.
- ai-service: `WHISPER_WORKER_URL` 회귀 테스트 삭제 + Kafka producer/polling 회귀 신규. 회화 라우터 / speech-router / conversation consumer 동작은 변화 없음.
- Infra/runpod: whisper Pod 이 `_build_pod_env` 의 Kafka 분기로 합류. `_resolve_pod_ports` 가 모든 Pod 에 대해 `""` 반환.

## 후속 (별 PR / 운영 액션)

1. **응답 cache 의 multi-instance 처리** — 현재 `_pending_responses` 는 ai-service 단일 process 의 in-memory dict. ai-service 를 여러 instance 로 띄울 경우 publish 한 instance 와 다른 instance 가 응답을 받을 수 있음. consumer-group 가 ai-service 인스턴스당 하나의 partition 만 받게 하거나 (broker 측 sticky), 또는 jobId routing 키 + sticky partitioner 도입. 현재 ai-service 는 단일 instance 라 즉시 문제 아님.
2. **TTL 정책** — `_pending_responses` 가 타임아웃 흘러간 jobId 의 잔여를 안고 있을 가능성. 현재 `_discard_pending` 가 transcribe finally 에서 호출되므로 정상 path 는 누수 없음. 비정상 종료 시 sweeper task 검토 필요.
3. **Kafka topic 운영 — broker 측 토픽 생성** — `whisper_request` / `whisper_response` 가 자동 생성되도록 `KAFKA_AUTO_CREATE_TOPICS_ENABLE=true` 가 이미 설정돼 있다면 별도 액션 불필요. partition 수는 speech 와 동일하게 두면 됨 (기본 1 — 단일 worker 라 충분).
