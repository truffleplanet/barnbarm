# ai-worker 배포 인수인계

대상: 인프라 운영자. 이 문서를 따라가면 `BE/ai-worker`를 RunPod Pod에 띄우고 운영 Kafka(GCP)와 연결할 수 있다. 코드/추론 로직은 [AI/docs/asr-serving-handoff.md](../../AI/docs/asr-serving-handoff.md) 참고.

## 한눈에 — 전체 흐름

```
                          speech_request
   EC2 ai-service ─────────────────────────▶ ┌──────────────────┐
                                            │  GCP Kafka       │
                ◀───────────────────────── │                  │
                          speech_response   └──────────────────┘
                                                    ▲ ▼
                                    ┌──────────────────────────┐
                                    │  RunPod Pod              │
                                    │   ai-worker (Kafka csm)  │
                                    │   · wav2vec2 (HF baked)  │
                                    │   · 음소 진단 / 어댑터   │
                                    └──────────────────────────┘
```

* **Kafka**: ai-service(EC2), ai-worker(RunPod) 모두 GCP Kafka 브로커 사용 (Infra/kafka, PLAINTEXT)
* **모델 weight**: 빌드 시점에 HF private repo에서 받아 `/models/asr`에 굽힘
* **컨테이너 레지스트리**: Docker Hub private (`<user>/bareun-ai-worker`)
* **운영 모드**: RunPod **Pod** 단일. 자동 배포는 [Infra/runpod/deploy.py](../../Infra/runpod/deploy.py)가 SDK로 처리

## 인계 작업 1회성 셋업

### 1. Docker Hub

- 계정 + private repo `bareun-ai-worker` 생성
- repo 전체 경로: `<dh-user>/bareun-ai-worker`

### 2. HuggingFace 토큰

- https://huggingface.co/settings/tokens — fine-grained token, repo `seunghun9927/bareun-wav2vec2-korean-phoneme` **Read**

### 3. RunPod API 키

- https://www.runpod.io/console/user/settings → API Keys
- Pod write 권한 가진 키 발급

### 4. Jenkins credentials

Jenkins → Credentials → 적절한 store. 기존 컨벤션(`deploy_env_main_api` / `deploy_env_kafka` / `deploy_env_monitoring`)과 동일하게 **서비스당 env 파일 하나 + 별도 자격**.

| ID | 종류 | 값 |
|---|---|---|
| `deploy_env_ai_worker` | **Secret file** | `Infra/runpod/.env.example`을 채운 `.env` 파일 업로드. 필드: `HF_TOKEN`, `RUNPOD_API_KEY`, `KAFKA_BOOTSTRAP_SERVERS`, (옵션) `POD_NAME` 등 |
| `dockerhub-credentials` | Username with password | DH 계정 + PAT |
| `gitlab-token-text` | Secret text | (이미 존재, 다른 스테이지에서 공용) |

`deploy_env_ai_worker` 파일 예시 (Jenkins에 업로드할 내용):
```
HF_TOKEN=hf_xxxxxxxxxxxxxxxxxxxxxxxx
RUNPOD_API_KEY=rpa_xxxxxxxxxxxxxxxx
KAFKA_BOOTSTRAP_SERVERS=1.2.3.4:9092
POD_NAME=bareun-ai-worker
POD_GPU_TYPE=NVIDIA L4
POD_CLOUD_TYPE=COMMUNITY
SURFACE_POLICY=l1_only
```

이후 환경변수 추가 시 Jenkinsfile은 건드릴 필요 없이 이 파일만 갱신.

### 5. 첫 Jenkins 빌드 트리거

develop merge 시 `CD - Build & Deploy (ai-worker)` 스테이지 자동 실행:

```
1. docker build (HF에서 모델 자동 다운로드 + 굽기, ~10분)
2. docker push  <hub>/bareun-ai-worker:<commit-sha>, :latest
3. python Infra/runpod/deploy.py --image <hub>/bareun-ai-worker:<commit-sha>
     → Pod 처음이면 create
     → 같은 image면 no-op
     → 다른 image면 stop + terminate + create
```

수동 트리거도 가능 — Jenkins UI에서 develop 빌드 재실행.

## 일상 운영

### 새 코드 배포

develop에 머지 → Jenkins 자동 실행 → Pod 자동 갱신. 콘솔 작업 0번.

### 비용 절감 (stop/start)

야간/주말 등 트래픽 0인 시간엔 Pod stop. 사용 시간엔 start.

```bash
# stop (상태 보존, 빠른 재개)
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.stop_pod(p['id']) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"

# start
python -c "import runpod, os; runpod.api_key=os.environ['RUNPOD_API_KEY']; \
    [runpod.resume_pod(p['id'], gpu_count=1) for p in runpod.get_pods() if p['name']=='bareun-ai-worker']"
```

stop 동안 ai-service의 speech_request는 Kafka 큐에 쌓였다가 start 후 자동 소진. **요청 손실 없음**, 대기 시간만 늘어남.

Cron 예시 — 매일 22:00 stop, 09:00 start (운영 안정화 후 도입 권장):
```cron
0 22 * * * /path/to/runpod-stop.sh
0  9 * * * /path/to/runpod-start.sh
```

### Pod 로그 확인

RunPod 콘솔 → Pod 클릭 → Logs 탭. 실시간 tail / 검색.

부팅 직후 정상 로그 시퀀스:
1. `Loading PhonemeRecognizer checkpoint=/models/asr ... device=cuda`
2. `PhonemeRecognizer ready (sample_rate=16000)`
3. `ai-worker (kafka) consuming 'speech_request' group='ai-worker-group-speech' bootstrap=...`
4. 첫 요청 시 `Received speech_request: jobId=...` → `Published to speech_response: jobId=...`

## 환경변수 정리

### `Infra/main_api/.env` (Jenkins credential `deploy_env_main_api`)

이번 변경으로 추가할 항목 **없음**. `DEV_KAFKA_BOOTSTRAP_SERVERS` 기존 값 그대로 사용. ai-service가 같은 Kafka에 publish하면 RunPod ai-worker가 받음.

### Jenkins credentials

위 §4. 자격 store에 등록.

### RunPod Pod env

`Infra/runpod/deploy.py`가 자동 주입. 수동 설정 불필요. 추가하려면 `deploy.py` 의 `_build_pod_env()`에 키 추가.

### `BE/ai-worker/.env` (로컬 dev)

운영 무관. 로컬에서 Kafka 직접 호출로 디버깅할 때만.

## 트러블슈팅

- **Pod 시작 후 `FileNotFoundError: MODEL_CHECKPOINT_DIR does not exist`**
  - 빌드 단계 HF download 실패. Jenkins 로그에서 `huggingface-cli download` 확인. HF_TOKEN 권한이 read인지, repo id 정확한지.

- **컨테이너 `NoBrokersAvailable` / Kafka timeout**
  - `KAFKA_BOOTSTRAP_SERVERS`가 RunPod에서 도달 가능한 주소인지. GCP 방화벽이 RunPod outbound IP 대역을 허용하는지 (초기 테스트엔 0.0.0.0/0 9092 임시 허용 후 좁히는 방식 권장).

- **메시지는 받지만 응답 안 감** (`Received` 만 있고 `Published` 없음)
  - 추론 중 예외. `pipeline failed jobId=...` 로그 확인.
  - 가장 흔한 원인: 오디오 base64 디코딩 실패 (ai-service 측이 wav 아닌 컨테이너로 인코딩) → soundfile 에러.
  - 두 번째: GPU OOM (L4 24GB는 충분하지만 잠재 leak 확인).

- **모든 word가 `(불명확)` + `읽기 오류`**
  - utterance 가드 트리거. canonical/realized 음소 길이 차이 큼.
  - 마이크 품질 / SNR / 사용자가 다른 문장 읽음 등이 원인. 해결책은 모델/임계값 영역.

- **Jenkins `deploy.py` 에서 `runpod.get_pods()` 가 비어있다는데 콘솔엔 Pod 존재**
  - `RUNPOD_API_KEY`가 다른 workspace 키. 콘솔에서 키 발급 시 올바른 workspace에 있는지 확인.

- **`deploy.py` 가 rotate 후 새 Pod가 즉시 healthy 안 됨**
  - 모델 굽힌 이미지라 첫 ASR 호출 시 transformers init + CUDA warmup ~10초. 정상.

## 후속 작업 시점

다음 마일스톤 (이 MR 외):

1. **stop/start 자동화 cron 도입** — 운영 사용 패턴 안정화 후
2. **Pod 다중 (HA)** — Pod 한 대 SPOF가 문제될 만큼 트래픽 늘면. consumer group 같은 그룹 ID로 N대 띄우면 partition 분산
3. **Network Volume 도입** — 모델 자주 swap할 필요 생기면 (현재는 이미지에 굽혀서 swap=재빌드)
4. **Conversation worker 신설** — 실제 Gemma 와이어링, mock-ai-worker 자리에
5. **Loki 로그 통합** — `python-logging-loki` 추가 + `LOKI_PUSH_URL` 환경변수
