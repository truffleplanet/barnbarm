# ASR 체크포인트 운영 전환 절차 (2026-05-19)

## 배경

Stage 3 학습 완료 — val PER **4.24%** (기존 Stage 2 대비 개선).  
새 체크포인트를 HuggingFace private repo에 업로드 완료.  
이 문서는 speech-worker / RunPod 운영 환경을 신규 체크포인트로 전환하는 절차를 기술한다.

## 새 체크포인트 정보

| 항목 | 값 |
|---|---|
| HF Repo | `seunghun9927/bareun-wav2vec2-korean-phoneme-v1` (private) |
| HF URL | https://huggingface.co/seunghun9927/bareun-wav2vec2-korean-phoneme-v1 |
| Global step | 75,495 (epoch 5) |
| val PER (overall) | **4.24%** |
| eval_loss | 0.245 |
| 학습 시간 | 7시간 41분 (V100 32GB) |

## 사전 조건

- RunPod Pod: L4 24GB (Pod mode, WebSocket 지원)
- HuggingFace token (`HF_TOKEN`) → speech-worker Pod에 환경변수로 주입
- speech-worker Docker image rebuild 필요

## 전환 절차

### 1. speech-worker Dockerfile 수정

speech-worker의 Dockerfile 또는 환경 설정에서 모델 checkpoint를 변경한다.

```dockerfile
# 기존 (이전 체크포인트)
ARG MODEL_CHECKPOINT=kresnik/wav2vec2-large-xlsr-korean

# 변경 후 (새 체크포인트)
ARG MODEL_CHECKPOINT=seunghun9927/bareun-wav2vec2-korean-phoneme-v1
```

또는 환경변수로 주입하는 경우:

```bash
MODEL_CHECKPOINT=seunghun9927/bareun-wav2vec2-korean-phoneme-v1
```

### 2. HF_TOKEN 환경변수 확인

private repo이므로 speech-worker에서 모델을 로드할 때 인증 토큰이 필요하다.

```bash
# RunPod Pod 환경변수 설정
HF_TOKEN=<huggingface_write_token>
```

speech-worker 코드에서 토큰 사용:

```python
from transformers import Wav2Vec2ForCTC, Wav2Vec2Processor
import os

MODEL_CHECKPOINT = os.getenv("MODEL_CHECKPOINT", "seunghun9927/bareun-wav2vec2-korean-phoneme-v1")
HF_TOKEN = os.getenv("HF_TOKEN")

processor = Wav2Vec2Processor.from_pretrained(MODEL_CHECKPOINT, token=HF_TOKEN)
model = Wav2Vec2ForCTC.from_pretrained(MODEL_CHECKPOINT, token=HF_TOKEN)
model.to("cuda")
model.eval()
```

### 3. Docker image 빌드 및 push

```bash
# speech-worker 디렉토리에서
docker build \
  --build-arg MODEL_CHECKPOINT=seunghun9927/bareun-wav2vec2-korean-phoneme-v1 \
  -t bareun-speech-worker:v2-per424 .

docker push <registry>/bareun-speech-worker:v2-per424
```

### 4. RunPod Pod 업데이트

1. RunPod 콘솔에서 기존 Pod 중지
2. Pod 환경변수에 `HF_TOKEN` 설정
3. 새 Docker image (`v2-per424`)로 Pod 재시작
4. Pod 기동 후 health check 확인:

```bash
curl http://<runpod-url>/health
# 기대 응답: {"status": "ok", "model": "seunghun9927/bareun-wav2vec2-korean-phoneme-v1"}
```

### 5. 연기 테스트 (Smoke Test)

```python
import requests

# 테스트 오디오로 발음 분석 요청
resp = requests.post(
    "http://<runpod-url>/transcribe",
    json={"audio_b64": "<base64_16k_wav>"}
)
result = resp.json()
# 기대: K-SAMPA phoneme sequence 반환
print(result["phonemes"])  # e.g., "aa nn nn ii oo nn ..."
```

### 6. 모니터링

전환 후 48시간 동안 다음 지표 모니터링:

- ASR 레이턴시 (p50 / p95)
- 에러율 (5xx)
- 실 사용자 PER (production evaluation)

---

## 롤백 절차

문제 발생 시 이전 체크포인트로 즉시 롤백:

```bash
# 환경변수를 기존 체크포인트로 변경
MODEL_CHECKPOINT=kresnik/wav2vec2-large-xlsr-korean

# Pod 재시작
```

---

## 업로드된 파일 목록

| 파일 | 크기 | 설명 |
|---|---|---|
| `model.safetensors` | 1.18GB | 모델 가중치 |
| `config.json` | 2.3KB | Wav2Vec2 모델 설정 |
| `vocab.json` | 465B | 39 K-SAMPA 음소 vocabulary |
| `preprocessor_config.json` | 214B | Feature extractor 설정 |
| `tokenizer_config.json` | 297B | CTC tokenizer 설정 |
| `special_tokens_map.json` | 96B | 특수 토큰 매핑 |
| `README.md` | 6.7KB | Model card |

총 크기: ~1.2GB

---

## 참고 문서

- Model card: `AI/docs/asr-model-card-v1.md`
- 업로드 스크립트: `AI/scripts/upload_asr_checkpoint_to_hf.py`
- ASR handoff: `AI/docs/asr-serving-handoff.md`
- Dataset handoff: `AI/docs/asr-dataset-handoff.md`
