# whisper-worker — 배포 노트

회화 STT(Whisper) 를 ai-service 에서 분리해 별도 RunPod GPU Pod 에서
운영. 트랙 K (2026-05-19) 에서 도입, **트랙 Q (2026-05-19) 에서 transport
를 HTTP/WS → Kafka 로 영구 전환.**

## 왜 분리?

- ai-service 는 EC2(main_api) CPU 에서 도는 것이 비용 / 운영 편의 면에서
  유리. STT 만 GPU 가 필요.
- 트랙 J1 은 ai-service 전체를 GPU Pod 로 옮기는 path A 를 검증했지만,
  실 결정은 **STT 만 분리(path B)**. failure isolation: ai-service 가
  죽어도 STT 가 살아있을 수 있고, GPU 비용 노출 면적 최소화.
- "기본 whisper" 안정성 우선 — `transformers.WhisperForConditionalGeneration`
  + PyTorch 표준 stack. faster-whisper 의 ctranslate2 weight 변환 단계를
  제거해서 KO fine-tune checkpoint 를 그대로 쓸 수 있게.
- **트랙 Q (2026-05-19)** — RunPod Pod 의 ID 가 야간 자동 종료/재생성 시마다
  바뀌어서 EC2 의 `WHISPER_WORKER_URL` 을 매번 rewrite 해야 했음. Kafka
  로 가면 worker 가 어느 Pod 에서 떠도 broker 가 정해진 토픽만 consume /
  publish 하므로 URL 갱신 자체가 사라짐. speech-worker / conversation-worker
  와 동일한 transport pattern.

## Transport — Kafka

| 토픽 | 방향 | payload 스키마 |
|---|---|---|
| `whisper_request` | ai-service → worker | `bareun_common.WhisperRequest` (base64 inline audio) |
| `whisper_response` | worker → ai-service | `bareun_common.WhisperResponse` (text, language, duration, model, segments?, error?) |

상세 스키마: `AI/packages/common/src/bareun_common/schemas.py`. 페이로드 모양
은 speech-worker `SpeechRequest` 와 정합 (base64 inline audio + jobId +
requestId). 운영 broker 가 이미 large message 허용 중 — 일반 발화 30 초
이하 ~1.3 MB.

healthcheck / metrics 만 HTTP 로 노출 (`/actuator/health`, `/metrics`).
inference 요청은 더 이상 HTTP 로 들어오지 않음.

## 모델

- 기본: `openai/whisper-large-v3-turbo` (Jenkins 가 이미지 build-time 에
  bake, ~1.6GB fp16, L4 24GB 여유 충분, large-v3 대비 2x 빠르고 정확도
  거의 동일).
- 교체: Jenkinsfile 의 `WHISPER_MODEL_ID` build-arg 변경 후 재빌드, 또는
  Pod ENV 로 HF repo id / 로컬 경로 토글 가능.
- Device / dtype 결정 (트랙 J1 약속 보존): `WHISPER_DEVICE=cuda` 명시 +
  CUDA 미가용 → hard fail. silent CPU fallback 금지.

## RunPod Pod 운영 (수동 / Jenkins 트리거)

```bash
# .env: RUNPOD_API_KEY, DH_USER/DH_PASS (Docker Hub), HF_TOKEN(선택),
#       KAFKA_BOOTSTRAP_SERVERS
docker build \
  --build-arg WHISPER_MODEL_ID=openai/whisper-large-v3-turbo \
  --build-arg HF_TOKEN="$HF_TOKEN" \
  -t $DH_USER/bareun-whisper-worker:$GIT_COMMIT \
  -t $DH_USER/bareun-whisper-worker:latest \
  -f BE/whisper-worker/Dockerfile .
docker push $DH_USER/bareun-whisper-worker:$GIT_COMMIT
docker push $DH_USER/bareun-whisper-worker:latest

cd Infra/runpod
python3 -m venv .venv && . .venv/bin/activate && pip install --quiet runpod
POD_NAME=bareun-whisper-worker \
POD_CONTAINER_DISK_GB=30 \
KAFKA_BOOTSTRAP_SERVERS="$KAFKA_BOOTSTRAP_SERVERS" \
python deploy.py create --image $DH_USER/bareun-whisper-worker:$GIT_COMMIT \
                       --respect-hours
```

Jenkins: `CD - Build & Deploy (whisper-worker)` stage 가 위 절차를
자동화. `deploy_env_runpod` 자격에서 RUNPOD_API_KEY / HF_TOKEN /
KAFKA_BOOTSTRAP_SERVERS 를 받음.

## ai-service 라우팅 — 트랙 Q 마이그레이션

`WHISPER_WORKER_URL` / `WHISPER_WORKER_WS_URL` / `WHISPER_WORKER_RETRIES`
env 는 더 이상 읽지 않는다. 운영 환경에서 다음을 정리:

1. **EC2 `Infra/main_api/.env`** — 위 세 env 를 제거 (안 빼도 무해하지만
   confusing). 보존: `WHISPER_WORKER_TIMEOUT_S` (Kafka 응답 timeout,
   기본 30 초), `WHISPER_LANGUAGE`, `WHISPER_BEAM_SIZE`.
2. **`deploy_env_runpod`** — `KAFKA_BOOTSTRAP_SERVERS` 가 채워져 있는지
   확인 (speech / conversation 과 공유). 신규 변수 없음.

상세 절차: `AI/docs/archive/whisper-kafka-transport-2026-05-19.md`.

## 검증

```bash
# 단위 (모델 로드 없이 resolver / segment parser / settings / kafka handler)
(cd BE/whisper-worker && uv run pytest -q)

# smoke (HF 다운로드 시간 들임 — CI 에선 skip).
# Kafka broker + worker 둘 다 떠 있는 환경에서 ai-service /conversations/analyze
# 를 실제 audio 로 호출해서 round-trip 검증.
```
