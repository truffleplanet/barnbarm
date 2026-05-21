# Bareun AI — 학습 모노레포

AI 파이프라인의 학습·실험 코드입니다. 실제 서빙은 [../BE/ai-service](../BE/ai-service)에서 담당합니다.


## 폴더 구조

```
packages/
  common/     # I/O 스키마, 오디오 유틸, 트래커 인터페이스, 레지스트리, 시드
  g2p/        
  tts/        
  asr/         
  scoring/    
  feedback/  
configs/      # Hydra 설정 (module / model / data / experiment 그룹)
scripts/      # 학습 진입점 (train.py 등)
docs/
```

## 빠른 시작

```bash
make setup                                          # uv sync + pre-commit install
make fmt                                            # ruff format
make lint                                           # ruff check --fix
make test                                           # pytest
make train MODULE=asr ARGS="model=wav2vec2_xlsr"    # Hydra 학습 실행
```

## 툴체인

| 항목 | 선택 |
|---|---|
| Python | 3.11 고정 (Hydra 호환성) |
| 패키지 매니저 | uv (workspace 모드) |
| Lint / 포맷 | ruff (pre-commit 강제) |
| 설정 관리 | Hydra + structured configs |
| Docker | 추론 배포용만. 학습은 GPU 서버에서 `uv` 직접 실행. |

## 모듈 간 I/O 계약

모든 모듈 간 데이터 형식은 [packages/common/src/bareun_common/schemas.py](packages/common/src/bareun_common/schemas.py)에 Pydantic 모델로 정의돼 있습니다. `BE/ai-service`도 같은 타입을 import해 학습 코드와 서빙 코드의 스키마가 자동으로 일치합니다.

## 데이터셋

ASR 학습용 한국어 phoneme 데이터셋은 `AI/data/`에 준비되어 있습니다 (gitignored). 상태·경로 규칙·다음 단계는 [docs/models/asr-dataset-handoff.md](docs/models/asr-dataset-handoff.md) 참고. 학습 코드 작성 전 반드시 §2 (wav 경로 해석 규칙) 확인.
