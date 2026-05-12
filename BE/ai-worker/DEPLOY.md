# ai-worker 배포 인수인계

대상: 인프라 운영자. 이 문서를 따라가면 `BE/ai-worker`를 RunPod Pod에 띄우고 운영 Kafka(GCP)와 연결할 수 있다. 코드/추론 로직은 [AI/docs/asr-serving-handoff.md](../../AI/docs/asr-serving-handoff.md) 참고.

## 한눈에 — 전체 흐름

```
                                ┌──────────────────┐
                  speech_request │  RunPod Pod      │
   EC2 ai-service ──────────────▶│  (ai-worker)     │
                  speech_response│                  │
                ◀──────────────  │  · wav2vec2 ASR  │
                                 │  · 음소 진단      │
                                 │  · 어댑터 변환    │
                                 └──────────────────┘
   (mock-ai-worker는 conversation 토픽만 처리, EC2 같이 떠 있음)
```

* **Kafka**: 셋 다 같은 GCP Kafka 브로커를 사용 (Infra/kafka, PLAINTEXT)
* **모델 weight**: 이미지 빌드 시점에 HF private repo에서 받아 `/models/asr`에 굽힘 (런타임 외부 의존 0)
* **레지스트리**: Docker Hub private repo

## 현재 진행도 (이 MR 기준)

✅ 완료
- `BE/ai-worker/` 코드 + 50 unit 테스트 통과
- AI 패키지 222/222 통과
- HF private repo 업로드: `seunghun9927/bareun-wav2vec2-korean-phoneme`
- Dockerfile: 빌드 시 HF에서 모델 자동 다운로드
- Jenkinsfile: `CD - Build & Push (ai-worker)` 스테이지 추가
- `Infra/main_api/docker-compose.yml`: mock-ai-worker speech 토픽 비활성화

❌ 인프라 측 인계 작업 (이 문서)
- Jenkins credential 등록 (HF, Docker Hub)
- Docker Hub private repo 생성
- 첫 Jenkins 빌드 트리거
- RunPod Pod 생성 + env 주입

❌ 이번 MR 범위 외 (후속)
- RunPod 자동 배포 자동화 (현재는 수동 Restart)
- HTTP transport 활성화 (Serverless 가능성)
- Conversation worker 실제 AI 와이어링

## 인계 작업 절차

### 1. Docker Hub 준비

- 계정 생성 또는 기존 계정 사용
- private repository 1개 생성: `bareun-ai-worker` (정확한 이름 사용 — Jenkinsfile이 이 이름 기준으로 푸시)
- repo 전체 경로: `<dh-user>/bareun-ai-worker`

### 2. HuggingFace 토큰 발급

- https://huggingface.co/settings/tokens
- **Fine-grained token** 생성 권장 (Classic 대신)
- 권한: `seunghun9927/bareun-wav2vec2-korean-phoneme` 에 대한 **Read** 만
- 토큰 문자열 복사 (`hf_xxx...`)

### 3. Jenkins credential 등록

Jenkins → Manage Jenkins → Credentials → 적절한 store (Global 또는 folder-scoped)

| ID | 종류 | 값 |
|---|---|---|
| `dockerhub-credentials` | Username with password | Docker Hub user / Docker Hub access token (비밀번호 대신 PAT 권장) |
| `hf-token` | Secret text | 위 2번에서 받은 `hf_xxx...` |

**ID 문자열은 정확히 위 그대로 사용** — Jenkinsfile의 `credentialsId` 와 매칭됨.

### 4. 첫 빌드 트리거

develop에 머지가 일어나면 자동으로 다음 스테이지가 실행됨:

```
CD - Build & Push (ai-worker)
  → docker build --build-arg HF_TOKEN=*** ...
  → docker push <dh-user>/bareun-ai-worker:<commit-sha>
  → docker push <dh-user>/bareun-ai-worker:latest
```

빌드 소요: ~10~15분 예상 (3GB 이상 의존성 + 1.2GB 모델 다운로드 + Docker 이미지 ~4.5GB).

수동 트리거도 가능 — Jenkins 콘솔에서 develop 빌드를 "Build with Parameters" 등으로 실행.

### 5. RunPod Pod 생성

#### 인스턴스 사양

- **GPU**: NVIDIA L4 (24GB VRAM, Community Cloud 가능)
- **Disk**: 컨테이너 디스크 최소 20GB (이미지 ~4.5GB + 작업 공간)
- **Network**: 별도 Network Volume 불필요 (모델 이미지에 굽힌 상태)

#### Pod Template 설정

| 항목 | 값 |
|---|---|
| Container Image | `<dh-user>/bareun-ai-worker:latest` |
| Container Disk | 20GB |
| Expose HTTP Ports | (비워둠 — Kafka 인바운드만 사용) |
| Container Start Command | (비워둠 — Dockerfile CMD 사용) |

private 이미지라 Docker Hub 인증 등록 필요:
- RunPod → Settings → Container Registry Auth → Add Docker Hub credentials

#### 환경변수 (RunPod 콘솔 → Environment Variables)

**반드시 설정**:

| Key | Value | 설명 |
|---|---|---|
| `KAFKA_BOOTSTRAP_SERVERS` | `<GCP Kafka 외부 IP>:9092` | `Infra/main_api/.env`의 `DEV_KAFKA_BOOTSTRAP_SERVERS`와 동일 값 |

**기본값으로 두면 되는 것 (필요 시 오버라이드)**:

| Key | 기본값 | 비고 |
|---|---|---|
| `AI_WORKER_TRANSPORT` | `kafka` | Dockerfile ENV |
| `MODEL_CHECKPOINT_DIR` | `/models/asr` | Dockerfile ENV — 이미지에 굽힌 위치 |
| `MODEL_VOCAB_PATH` | `/models/asr/vocab.json` | 동상 |
| `MODEL_DEVICE` | `auto` | `cuda` 있으면 자동 사용 |
| `KAFKA_GROUP_ID` | `ai-worker-group` | mock-ai-worker와 분리됨 |
| `KAFKA_SPEECH_REQUEST_TOPIC` | `speech_request` | ai-service와 매칭 |
| `KAFKA_SPEECH_RESPONSE_TOPIC` | `speech_response` | 동상 |
| `KAFKA_AUTO_OFFSET_RESET` | `earliest` | |
| `SURFACE_POLICY` | `l1_only` | FP 방어 — 0% FP 검증됨 |
| `DEFAULT_L1` | (빈 값) | 학습자 L1 정보 없으면 L1 시그니처 매칭 안 함 |

전체 env 정의는 [`.env.example`](.env.example) 참조.

#### 첫 launch 확인

Pod 시작 후 로그:
1. `Loading PhonemeRecognizer checkpoint=/models/asr vocab=/models/asr/vocab.json device=cuda`
2. `PhonemeRecognizer ready (sample_rate=16000)` — 모델 로드 완료
3. `ai-worker (kafka) consuming 'speech_request' group='ai-worker-group-speech' bootstrap=...`
4. 첫 메시지 도착 시 `Received speech_request: jobId=...`
5. 처리 끝나면 `Published to speech_response: jobId=...`

## 환경변수 채우는 위치 정리

### `Infra/main_api/.env` (Jenkins credential `deploy_env_main_api`)

**이번 MR로 추가할 항목 없음**. `MOCK_SPEECH_ENABLED` / `MOCK_CONVERSATION_ENABLED`는 [`Infra/main_api/docker-compose.yml`](../../Infra/main_api/docker-compose.yml#L91-L92)에 하드코딩으로 박혀 있어 .env에 안 둠.

기존 `DEV_KAFKA_BOOTSTRAP_SERVERS`는 그대로 사용 — ai-service가 같은 Kafka에 publish하면 ai-worker가 받게 됨.

### `BE/ai-worker/.env` (로컬 dev — 선택)

로컬에서 ai-worker를 컨테이너 없이 직접 돌릴 때만 필요. `BE/ai-worker/.env.example` 복사해서 채우면 됨. **운영에는 안 쓰임**.

### Jenkins credentials (위 3번)

`dockerhub-credentials`, `hf-token` 두 개. .env가 아닌 Jenkins 자격 store에 등록.

### RunPod Pod 환경변수 (위 5번)

콘솔 입력. 필수는 `KAFKA_BOOTSTRAP_SERVERS` 하나뿐.

## 트러블슈팅

- **Pod 시작 후 `FileNotFoundError: MODEL_CHECKPOINT_DIR does not exist: /models/asr`**
  - 이미지 빌드 시 HF 다운로드가 실패했거나 layer가 잘렸음. Jenkins 빌드 로그에서 `huggingface-cli download` 단계 확인. HF_TOKEN 권한이 read인지, repo id가 정확한지.
- **컨테이너 부팅 시 `kafka-python NoBrokersAvailable` 또는 timeout**
  - `KAFKA_BOOTSTRAP_SERVERS` 값이 RunPod에서 outbound 접근 가능한 주소인지 확인. GCP 방화벽에서 RunPod outbound IP 대역(varying)을 허용해야 할 수도 있음. 임시로 0.0.0.0/0 9092 허용으로 테스트 후 좁히기.
- **메시지는 받지만 응답이 안 가** (`Received speech_request` 로그만, `Published` 없음)
  - 추론 중 예외 발생. `pipeline failed jobId=...` 로그 확인. 가장 흔한 원인: 오디오 base64 디코딩 실패 (ai-service 측 인코딩이 비-WAV 컨테이너일 경우). 두 번째: GPU OOM (L4 24GB는 충분하지만 다른 모델이 동시 로드 시 가능).
- **모든 word `(불명확)`로 표시 + `읽기 오류` 타입**
  - utterance 가드 트리거. canonical 음소 길이와 realized 길이가 너무 다를 때 발생. `surface=all` 디버그 로그 확인.
- **L1 시그니처가 비어있고 항상 generic feedback**
  - 요청 페이로드에 `l1` 필드 누락이거나 `DEFAULT_L1` 빈 값. ai-service에서 L1을 어떻게 전달하는지 점검.

## 후속 작업 시점

다음 마일스톤 (이 MR 외):
1. **RunPod SDK로 자동 restart 자동화** — 트래픽 안정 후
2. **Network Volume 도입** — 모델 자주 swap할 필요 생기면
3. **HTTP transport 활성화 + Serverless 전환** — 트래픽 패턴이 burst-heavy로 확인되면
4. **Conversation worker 신설** — Whisper + LLM 튜터 별도 Pod
