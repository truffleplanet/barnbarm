# BuildKit cache mount + registry cache (Track R) — 2026-05-19

## 배경

CI/CD 한 사이클이 약 30 분. 대부분이 3 개 worker 이미지의 모델 download +
bake 시간이다.

| Worker | 모델 | 크기 (대략) |
|---|---|---|
| speech-worker | wav2vec2 한국어 phoneme checkpoint | ~1GB |
| whisper-worker | Whisper large-v3-turbo (FP16) | ~1.6GB |
| conversation-worker | Gemma 4 E4B-it (safetensors) | ~8GB |

ec2-agent 는 단일 agent 라 local layer cache 가 있긴 하지만,
`docker builder prune -af` 또는 disk reclaim 으로 한 번 비워지면 매 빌드
마다 HuggingFace 에서 재 download 한다.

## 변경 요약

### 1. 3 worker Dockerfile (commit 93f3be4)

- 첫 줄에 `# syntax=docker/dockerfile:1.4` directive 추가 → BuildKit
  실험 기능 (cache mount) 활성화.
- 모델 download `RUN` 단계를 `RUN --mount=type=cache,...` 로 감싸 HF
  cache 가 layer 밖에 보존되도록 함.
  - speech-worker: `/root/.cache/huggingface` 만 mount.
  - whisper-worker, conversation-worker: HF + `/root/.cache/uv` 두 개
    mount (둘 다 `uvx --from huggingface_hub hf download` 사용).
- 기존 `rm -rf /root/.cache/...` 줄은 제거 — 캐시가 layer 밖에 있어 불필요.

### 2. Jenkinsfile 3 worker stage (commit 06298e6)

- `docker build` → `docker buildx build` 로 전환.
- `--cache-from=type=registry,ref=$IMAGE:buildcache` 와
  `--cache-to=type=registry,ref=$IMAGE:buildcache,mode=max` 추가.
  Docker Hub 의 `${IMAGE}:buildcache` tag 가 cache backend 가 된다.
- `--load` 로 buildx 결과를 local docker daemon 에 적재 (그래야 기존
  `docker push "$IMAGE_TAG"` 가 동작).
- buildx 안전 마진:
  - `docker buildx version || exit 1` — 에이전트에 buildx 없으면 즉시 fail.
  - `docker buildx create --name bareun-builder --bootstrap 2>/dev/null || true`
    + `docker buildx use bareun-builder` — parallel stage 의 race 회피.

### 적용 범위 / 미적용

| stage | buildx 적용? | 이유 |
|---|---|---|
| `CD - Build & Deploy (speech-worker)` | YES | 모델 layer 대상 |
| `CD - Build & Deploy (whisper-worker)` | YES | 모델 layer 대상 |
| `CD - Build & Deploy (conversation-worker)` | YES | 모델 layer 대상 |
| `CI - Build` (Infra/main_api `docker compose build`) | NO | compose v2 별도 의사결정 필요 |
| `CD - Deploy (Main API)` (`docker compose up -d --build`) | NO | 동상 |
| `CD - Deploy (Kafka / Monitoring)` | NO | 모델 download 없음 |

## 기대 효과

- **첫 빌드 (cache miss)**: 기존과 동일. `--cache-to` 가 buildcache tag
  를 새로 push 하므로 push 시간이 약간 추가될 수는 있음 (수십 초 단위).
- **두 번째 이후 (cache hit)**: 같은 모델 ID/revision 이라면 HF download
  layer 가 즉시 hit. worker stage 별 수 분 단축 (3 stage parallel 이므로
  전체 wall-clock 도 그에 비례해 단축).

정확한 단축 폭은 ec2-agent 의 네트워크 / Docker Hub pull 속도에 따라 다르
므로 첫 정상 빌드 + 두 번째 빌드의 stage timeline 을 Jenkins UI 에서 비교
해 확인할 것.

## 운영자 노트

### cache 무효화 (필요 시)

- 모델 weight 가 변경됐는데 같은 `HF_REPO_ID` / `WHISPER_MODEL_ID` /
  `HF_GEMMA_REPO_ID` 를 쓰는 등 의도와 다르게 stale 한 layer 가 살아남았
  다면:
  - Docker Hub 에서 해당 이미지의 `:buildcache` tag 를 수동 삭제. 다음
    빌드는 cache miss 로 정상 download.
  - 또는 빌드를 한 번 `docker buildx build --no-cache ...` 로 우회.
    (Jenkinsfile 수정 없이 ec2-agent 에 직접 들어가 실행)

### ec2-agent 에 buildx 가 없는 경우

빌드가 `buildx unavailable` 메시지로 즉시 실패. 운영자는 ec2-agent 에서
다음 중 하나로 설치:

```bash
# 최신 docker-buildx-plugin 설치 (Ubuntu 22.04+)
sudo apt-get install docker-buildx-plugin

# 또는 docker 가 standalone 이면 plugin 디렉토리에 binary 배치
mkdir -p ~/.docker/cli-plugins
curl -L https://github.com/docker/buildx/releases/latest/download/buildx-vX.Y.Z.linux-amd64 \
    -o ~/.docker/cli-plugins/docker-buildx
chmod +x ~/.docker/cli-plugins/docker-buildx
```

### bareun-builder 가 깨진 경우

`docker buildx use bareun-builder` 가 실패하면 한 번 reset:

```bash
docker buildx rm bareun-builder
# 다음 빌드 stage 가 자동으로 재생성
```

## 회귀 검증

- Jenkinsfile 변경은 heredoc 안 shell script 영역만 — Groovy 파싱 영향 없음.
- Dockerfile 변경은 cache mount syntax 추가만 — `# syntax=docker/dockerfile:1.4`
  가 없거나 buildx 가 활성화 안 되면 `RUN --mount=...` 가 syntax error 로
  떨어지지만, 두 변경이 함께 들어왔으므로 그 risk 는 닫힘.
- 운영 환경 실제 빌드에서 worker stage timeline 추적 필요.
