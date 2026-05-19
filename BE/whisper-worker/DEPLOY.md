# whisper-worker — 배포 노트

회화 STT(Whisper) 를 ai-service 에서 분리해 별도 RunPod GPU Pod 에서
운영. 트랙 K (2026-05-19).

## 왜 분리?

- ai-service 는 EC2(main_api) CPU 에서 도는 것이 비용 / 운영 편의 면에서
  유리. STT 만 GPU 가 필요.
- 트랙 J1 은 ai-service 전체를 GPU Pod 로 옮기는 path A 를 검증했지만,
  실 결정은 **STT 만 분리(path B)**. failure isolation: ai-service 가
  죽어도 STT 가 살아있을 수 있고, GPU 비용 노출 면적 최소화.
- "기본 whisper" 안정성 우선 — `transformers.WhisperForConditionalGeneration`
  + PyTorch 표준 stack. faster-whisper 의 ctranslate2 weight 변환 단계를
  제거해서 KO fine-tune checkpoint 를 그대로 쓸 수 있게.

## API

- **POST `/v1/transcribe`** — multipart/form-data
  - `audio`: WAV/FLAC/OGG/MP3 파일
  - `language` (default `ko`), `beam_size` (default 1), `return_segments` (bool)
  - 응답: `{"text", "language", "duration", "model", "segments"?}`

- **WS `/v1/transcribe-ws`**
  - 첫 frame: JSON config `{"language":"ko","beamSize":1,"requestId":"..."}`
    (전부 optional)
  - 이후 binary frame: audio bytes (WAV 권장; 서버는 마지막에 한 번 디코드)
  - 종료: text frame `{"type":"end"}` 또는 close. 서버가 `{"type":"transcript",
    "text": ..., ...}` 응답 후 close.

- 헬스: `/actuator/health`, `/actuator/live`, `/actuator/ready` (모델 로드 완료 시 UP)
- 메트릭: `/metrics` (Prometheus)

## 모델

- 기본: `openai/whisper-small` (image bake — 다운로드 한 번이면 됨, 500MB)
- 운영 권장: `openai/whisper-large-v3` 또는 `seastar105/whisper-small-ko-zeroth`
  (KO fine-tune). large-v3 fp16 는 ~3GB, L4 24GB 여유 충분.
- 교체: Jenkinsfile 의 `WHISPER_MODEL_ID` build-arg 변경 후 재빌드, 또는
  Pod ENV 로 HF repo id / 로컬 경로 토글 가능.

## RunPod Pod 운영 (수동 / Jenkins 트리거)

```bash
# .env: RUNPOD_API_KEY, DH_USER/DH_PASS (Docker Hub), HF_TOKEN(선택)
docker build \
  --build-arg WHISPER_MODEL_ID=openai/whisper-small \
  --build-arg HF_TOKEN="$HF_TOKEN" \
  -t $DH_USER/bareun-whisper-worker:$GIT_COMMIT \
  -t $DH_USER/bareun-whisper-worker:latest \
  -f BE/whisper-worker/Dockerfile .
docker push $DH_USER/bareun-whisper-worker:$GIT_COMMIT
docker push $DH_USER/bareun-whisper-worker:latest

cd Infra/runpod
python3 -m venv .venv && . .venv/bin/activate && pip install --quiet runpod
POD_NAME=bareun-whisper-worker \
POD_CONTAINER_DISK_GB=20 \
python deploy.py create --image $DH_USER/bareun-whisper-worker:$GIT_COMMIT \
                       --respect-hours
```

Jenkins: `CD - Build & Deploy (whisper-worker)` stage 가 위 절차를
자동화. `deploy_env_runpod` 자격에서 RUNPOD_API_KEY/HF_TOKEN 을 받음.

## ai-service 라우팅

`WHISPER_WORKER_URL=https://<pod-id>-8004.proxy.runpod.net` 을 EC2
main_api 의 ai-service 환경에 주입. 미설정 시 ai-service 가 명시적
RuntimeError 로 부팅 실패 (silent local-fallback 금지).

WS 라우팅이 필요하면 `WHISPER_WORKER_WS_URL=wss://...` 도 함께. 미설정 시
HTTP URL 의 scheme 만 ws/wss 로 바꿔 사용.

## 검증

```bash
# 단위 (모델 로드 없이 resolver / segment parser / settings)
(cd BE/whisper-worker && uv run pytest -q)

# smoke (HF 다운로드 시간 들임 — CI 에선 skip)
WHISPER_MODEL_ID=openai/whisper-tiny \
  uv run python -m app.main &
curl -F audio=@sample.wav http://localhost:8004/v1/transcribe
```
