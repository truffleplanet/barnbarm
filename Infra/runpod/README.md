# Infra/runpod

RunPod Pod 운영용 IaC. `deploy.py`가 RunPod SDK로 Pod을 idempotent하게 생성/갱신한다.

## 한눈에

- 운영 모드: **RunPod Pod** (Serverless 아님).
- 워커 컨테이너(`speech-worker` 또는 `conversation-worker`)는 Kafka consumer로 동작 — `Infra/main_api`의 ai-service가 publish, GCP Kafka가 큐, Pod이 consume.
- Pod별 1대로 충분 (저트래픽). Pod 다운 시 메시지는 Kafka에 쌓였다가 Pod 부팅 후 자동 소진.
- 비용 절감은 **terminate ↔ recreate** — 야간/주말 cron으로 stop, 운영시간 시작 시 새로 생성.

## 세 Pod 운영 — speech / conversation / whisper

`deploy.py`는 단일-Pod 도구이고 식별자는 `POD_NAME` env. 같은 스크립트로 세 Pod을 분리 관리한다.

| 워커 | 이미지 | 통신 | POD_NAME | 컨테이너 디스크 | 포트 |
|---|---|---|---|---|---|
| speech-worker | `<dh>/bareun-speech-worker` | Kafka `speech_*` | `bareun-speech-worker` (기본) | 20GB | 8002 (내부) |
| conversation-worker | `<dh>/bareun-conversation-worker` | Kafka `conversation_*` | `bareun-conversation-worker` | 30GB | 8003 (내부) |
| whisper-worker (Track K) | `<dh>/bareun-whisper-worker` | HTTP/WS (RunPod proxy) | `bareun-whisper-worker` | 20GB | **8004 (proxy 노출)** |

자격(`RUNPOD_API_KEY`, `HF_TOKEN`, `KAFKA_BOOTSTRAP_SERVERS`)은 하나의 공유 JCasC file credential `deploy_env_runpod` 으로 통합. Pod별로 다른 값(`POD_NAME`, `POD_CONTAINER_DISK_GB`)은 Jenkinsfile stage가 직접 export.

whisper-worker 는 Kafka 가 아니라 HTTP+WebSocket 으로 ai-service 와 직접 통신. RunPod 의 `https://<pod-id>-8004.proxy.runpod.net` 가 외부에 노출 (deploy.py 가 자동으로 8004/http 포트 expose).

## 사용

### 로컬에서 한 번 띄우기

```bash
cd Infra/runpod
uv venv && uv sync
cp .env.example .env  # RUNPOD_API_KEY, HF_TOKEN, KAFKA_BOOTSTRAP_SERVERS 채움
set -a; source .env; set +a

# speech-worker (기본)
python deploy.py create --image <dh-user>/bareun-speech-worker:latest

# conversation-worker — POD_NAME만 셸에서 override
POD_NAME=bareun-conversation-worker POD_CONTAINER_DISK_GB=30 \
    python deploy.py create --image <dh-user>/bareun-conversation-worker:latest

# whisper-worker (Track K) — 8004 HTTP 자동 expose
POD_NAME=bareun-whisper-worker POD_CONTAINER_DISK_GB=20 \
    python deploy.py create --image <dh-user>/bareun-whisper-worker:latest
```

### Jenkins에서

`Jenkinsfile`의 `CD - Build & Deploy (speech-worker)` / `CD - Build & Deploy (conversation-worker)` 두 stage가 develop merge 시 병렬 실행. 두 stage 모두 같은 `deploy_env_runpod` credential을 받지만 stage 자체에서 `POD_NAME` / `POD_CONTAINER_DISK_GB` 를 export해 각자의 Pod을 다룬다.

### 수동 조작 — `control.sh`

```bash
./control.sh status                                       # speech Pod 상태
./control.sh stop                                         # speech Pod terminate
./control.sh start --image truffleplanet/bareun-speech-worker:abc123

POD_NAME=bareun-conversation-worker ./control.sh status   # conversation Pod 조회
POD_NAME=bareun-conversation-worker ./control.sh stop
```

`control.sh`는 `POD_NAME` 값에 따라 기본 IMAGE를 다르게 잡으므로 `--image` 생략 시에도 적절한 :latest 를 쓴다.

## 환경변수

전체 목록은 `.env.example` 참조. 필수 3가지:

| 변수 | 출처 |
|---|---|
| `RUNPOD_API_KEY` | RunPod 콘솔 → Settings → API Keys |
| `HF_TOKEN` | speech용 wav2vec2 + conversation용 Gemma 둘 다 read 가능한 fine-grained token |
| `KAFKA_BOOTSTRAP_SERVERS` | `Infra/main_api/.env`의 `DEV_KAFKA_BOOTSTRAP_SERVERS`와 동일 값 |

## 함정

- **이미지 굽기 + Pod 재생성**: Pod의 running container는 image swap 불가. `deploy.py`는 새 이미지가 오면 **stop + terminate + create**로 처리 — 약 30~60초 다운타임 (Kafka에 큐잉되어 손실은 없음).
- **stop_pod와 terminate_pod 차이**: stop은 상태 보존, terminate는 디스크까지 제거. `deploy.py`는 이미지 갱신 시 terminate; 야간 자동 정지도 terminate 패턴(stopped Pod이 며칠 후 resume 실패하는 사례 회피).
- **`POD_VOLUME_GB=0`**: 영속 볼륨 없음. 모델 가중치는 이미지에 굽혀 있으므로 Pod 재생성에 영향 없음.
- **POD_NAME 단일 출처**: 공유 .env에 POD_NAME 두면 두 stage가 같은 Pod을 두고 싸움. Jenkinsfile stage 또는 셸 prefix가 단일 출처.
- **Community vs Secure**: 비용 차 약 2배. Community에서도 L4는 안정적. dev는 Community, 안정 후 Secure 검토.

## 관련

- speech-worker 이미지 빌드: `BE/speech-worker/Dockerfile`
- conversation-worker 이미지 빌드: `BE/conversation-worker/Dockerfile`
- whisper-worker 이미지 빌드 (Track K): `BE/whisper-worker/Dockerfile`
- 운영 절차 전반: `BE/speech-worker/DEPLOY.md`, `BE/conversation-worker/DEPLOY.md`, `BE/whisper-worker/DEPLOY.md`
- BE/AI 응답 컨트랙트: `AI/docs/be-ai-contract.md`
- Whisper Pod 아키텍처 (Track K): `AI/docs/whisper-runpod-pod-architecture-2026-05-19.md`
