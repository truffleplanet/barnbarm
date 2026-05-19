# Whisper STT — RunPod 별도 Pod 분리 (Track K)

날짜: 2026-05-19
관련 트랙: Track J1 (ai-service 전체 GPU Pod) — 본 트랙은 그 대안인 **STT 분리** path 를 실제 구현.
후속 트랙: **Track Q (2026-05-19)** — 본 문서의 HTTP/WS transport 결정을 **Kafka 기반**으로 영구 전환. 본 문서의 "ai-service 측 변경" / "RunPod 측 변경" 단락은 Track Q 이전의 시점 스냅샷. 현재 운영 상태는 [whisper-kafka-transport-2026-05-19.md](./whisper-kafka-transport-2026-05-19.md) 참조.

## 결정

회화 STT(Whisper) 추론을 **`BE/whisper-worker` 신규 RunPod GPU Pod** 으로 분리한다.

* ai-service 는 EC2 main_api (CPU) 에 그대로 유지.
* ai-service 는 모델을 in-process 로딩하지 않고 `WHISPER_WORKER_URL` 로 HTTP/WS 클라이언트 호출.
* whisper-worker Pod 는 RunPod L4 24GB 에서 `transformers.WhisperForConditionalGeneration` + PyTorch CUDA 로 추론.

### 트랙 J1 (옵션 A) 와의 차이

| 항목 | Track J1 (옵션 A) | Track K (옵션 B, 본 작업) |
|---|---|---|
| GPU 호스트 | ai-service 전체 | STT 만 별도 Pod |
| 라이브러리 | `faster-whisper` (ctranslate2) | `transformers` + PyTorch (기본 whisper) |
| 사용자 요구 | "GPU 가속" | "안정성 우선 + 기본 whisper" |
| Failure isolation | ai-service down → 전체 down | whisper-worker down 만 → 다른 API 살아있음 |
| 비용 노출 면적 | ai-service 전체 GPU $0.80/hr | STT 만 GPU, 나머지는 EC2 CPU |
| 모델 교체 | Dockerfile.gpu + 재빌드 | `WHISPER_MODEL_ID` env 만 토글 가능 |

사용자 요구 "기본 whisper 안정성 우선" 을 transformers + PyTorch 표준 stack 으로 해석. faster-whisper 가 RTF 는 더 빠르지만 ctranslate2 가 weight 변환 단계를 강제해서 KO fine-tune checkpoint 마다 변환 비용을 부담. transformers 는 `model.from_pretrained()` 로 어떤 HF Whisper checkpoint도 동일 API 로 적재 가능 → 운영 면에서 더 검증된 path.

## 아키텍처

```
Browser → api-gateway → ai-service (EC2 / Python 3.12)
                            │
                            │  HTTP POST /v1/transcribe
                            │  WS   /v1/transcribe-ws
                            ▼
                whisper-worker Pod (RunPod L4 / Python 3.11)
                    transformers.WhisperForConditionalGeneration
                    + PyTorch CUDA / torchaudio
```

* whisper-worker 는 Kafka 가 아니라 HTTP+WS 로 동기 통신 — STT 가 회화 분석의 critical path 에 있고 결과 지연 시 그 자체로 사용자 응답 지연이라 큐잉 의미 약함.
* RunPod proxy (`https://<pod-id>-8004.proxy.runpod.net`) 가 외부 노출 — TLS 종단 + 인증 없음 (worker 가 internal LAN 등가, 추후 토큰 검증 추가 가능).
* speech-worker / conversation-worker 는 기존 Kafka 패턴 그대로 유지.

## API

### POST `/v1/transcribe` — Batch

`multipart/form-data` :

| 필드 | 타입 | 기본 |
|---|---|---|
| `audio` | file (WAV/FLAC/OGG/MP3) | — |
| `language` | str | `ko` |
| `beam_size` | int | 1 (greedy) |
| `return_segments` | bool | false |
| `request_id` | str | (선택) |

응답:

```json
{
  "text": "안녕하세요.",
  "language": "ko",
  "duration": 1.5,
  "model": "openai/whisper-small",
  "segments": [{"start": 0.0, "end": 1.5, "text": "안녕하세요."}]
}
```

### WebSocket `/v1/transcribe-ws` — Streaming

* 클라이언트는 첫 text frame 으로 config 전달 (선택적): `{"language":"ko","beamSize":1,"requestId":"..."}`
* 이후 binary frame 으로 audio chunk 스트리밍 (WAV 권장; 서버는 마지막에 한 번 디코드).
* 종료: text frame `{"type":"end"}` 또는 close.
* 서버 응답: `{"type":"transcript", "text": "...", "duration": ..., "language": "ko"}` 후 close.

현재는 utterance 끝에 한 번 추론하는 "deferred batch" — 진정한 partial 스트리밍 (every N seconds 부분 transcript) 은 회화 분석 시나리오의 RTF (~0.05) 와 utterance 길이 (≤30s) 를 감안하면 단발 추론으로 충분. 추후 필요 시 transformers 의 `generate(streamer=...)` 로 확장.

### 헬스 / 메트릭

| 경로 | 의미 |
|---|---|
| `/actuator/health` | UP (앱 살아있음) |
| `/actuator/live` | UP |
| `/actuator/ready` | 모델 로드 완료 시 UP, 그 전 STARTING |
| `/metrics` | Prometheus exposition (`whisper_worker_*`) |

## 모델

### 채택 기본값

`openai/whisper-small` (이미지 build-time 에 bake, ~500MB).

* small + GPU fp16 → 한국어 RTF ~0.15 (L4 24GB 기준 안전한 기본).
* HF 다운로드가 image build 시 한 번이라 런타임 cold-start 깨끗.
* "기본 whisper" 요구 그대로.

### 운영 권장 업그레이드 후보

| Model | 크기 (fp16) | 한국어 WER | RTF on L4 |
|---|---|---|---|
| `openai/whisper-small` (기본) | 500MB | 보통 | ~0.15 |
| `openai/whisper-large-v3` | 3GB | 우수 | ~0.10 |
| `seastar105/whisper-small-ko-zeroth` | 500MB | 더 우수 (KO 도메인) | ~0.15 |
| `ghost613/whisper-large-v3-turbo-korean` | 1.5GB | 매우 우수 | ~0.05 |

전환 절차: Jenkinsfile build-arg `WHISPER_MODEL_ID=...` 변경 → develop merge → 이미지 재빌드.

### Device / dtype 결정 (트랙 J1 약속 보존)

* `WHISPER_DEVICE=auto` (기본) — cuda 가용 시 cuda, 아니면 cpu.
* `WHISPER_DEVICE=cuda` 명시 + CUDA 미가용 → **hard fail (ValueError)** — silent CPU fallback 금지. RTF 10x 차이가 production 에서 조용히 굳어지는 사고 차단.
* `WHISPER_DTYPE=auto` — cuda → fp16, cpu → fp32 (메모리 부담 최소화).

## ai-service 측 변경

| 파일 | 변경 |
|---|---|
| `BE/ai-service/pyproject.toml` | `faster-whisper` 제거 + `httpx>=0.27`, `websockets>=12.0` 추가 |
| `BE/ai-service/app/config/settings.py` | `whisper_model_size/device/compute_type` 4 필드 제거. `whisper_worker_url`, `whisper_worker_ws_url`, `whisper_worker_timeout_s`, `whisper_worker_retries`, `whisper_language`, `whisper_beam_size` 신설 |
| `BE/ai-service/app/services/whisper_service.py` | faster-whisper 인-프로세스 → httpx AsyncClient HTTP 클라이언트로 전환. `WhisperWorkerError` 신설 (silent fallback 금지). 재시도 (transient 5xx / 네트워크) 2 회 |
| `BE/ai-service/app/main.py` | lifespan 의 모델 warmup → worker URL 검증 + ping. URL 미설정 시 부팅 시점에 RuntimeError |
| `BE/ai-service/app/api/routes/conversation_router.py` | `transcribe` 호출에서 `WhisperWorkerError` 잡아서 `AppException(code=STT_UNAVAILABLE, 503)` 로 변환. 빈 문자열 silent return 금지 |

## RunPod 측 변경

* `Infra/runpod/deploy.py` — `_build_pod_env` 가 `POD_NAME==bareun-whisper-worker` 분기 시 Whisper 전용 env (모델 토글) 만 채움. `_resolve_pod_ports` 가 8004/http 자동 expose. 다른 두 Pod 의 env / ports 동작은 무변경 (회귀 0).
* `Infra/runpod/control.sh` — case 분기에 `bareun-whisper-worker` 추가.
* `Infra/runpod/README.md` — 세 Pod 표 + whisper 예시.
* `Infra/runpod/tests/test_deploy_pod_envs.py` (신규) — POD_NAME 분기 + 포트 결정 8 개 단위 테스트.

## Jenkins 변경

* 새 stage `CD - Build & Deploy (whisper-worker)` — speech / conversation 패턴 복제. `DOCKER_CONFIG` 격리 (parallel stage 사이 race 회피), retry 3 회 push, `--respect-hours` 로 운영시간 외 신규 생성 skip.
* build-arg `WHISPER_MODEL_ID` 노출 — `.env` (deploy_env_runpod) 에 두면 stage 가 자동 picking up. 미설정 시 `openai/whisper-small` 기본.

## 운영 / 라우팅

1. Jenkins 가 develop merge 시 세 Pod 전부 빌드 + RunPod rotate. 이 트랙 코드 변경만으론 라우팅 자동 변경 X.
2. EC2 main_api (`Infra/main_api/.env`) 에 `WHISPER_WORKER_URL=https://<pod-id>-8004.proxy.runpod.net` 을 추가 + `docker compose up -d` 로 ai-service 재시작.
3. WS URL 은 자동 도출 (scheme http→ws, https→wss). 별도 도메인이면 `WHISPER_WORKER_WS_URL` 명시.
4. `WHISPER_WORKER_URL` 미설정 시 ai-service 부팅 시점에 RuntimeError — 잘못된 라우팅 한복판에서 응답이 빈 문자열로 굳어지는 사고 차단.

## 회귀 영향

* `BE/whisper-worker`: 신규 (22 단위 테스트 통과).
* `BE/ai-service`: 70 / 70 단위 테스트 통과 (기존 58 + 신규 12). faster-whisper 의존 제거 → CPU 이미지 빌드 시간 단축.
* `Infra/runpod`: 8 / 8 단위 테스트 통과 (POD_NAME 분기 + 포트 expose).

## 후속 (별 PR / 운영 액션)

1. **`WHISPER_WORKER_URL` 운영 환경 셋팅** — Jenkins 가 deploy_env_runpod 에 추가 + main_api `.env` 에 동일 값 굽기.
2. **모델 업그레이드 결정** — small → large-v3 또는 KO fine-tune 으로 `WHISPER_MODEL_ID` 변경 후 image 재빌드.
3. **실측 RTF / WER** — RunPod 첫 배포 후 sample 회화 30 건으로 보정 (현재는 트랙 J1 추정치만 있음).
4. **인증** — RunPod proxy URL 은 public 이라 토큰 등 ai-service 측 인증 추가가 필요한 시점 결정.
5. **Streaming partial transcript** — utterance 가 30s 를 넘어가는 시나리오 (현재 없음) 가 생기면 transformers `generate(streamer=...)` 로 확장.
