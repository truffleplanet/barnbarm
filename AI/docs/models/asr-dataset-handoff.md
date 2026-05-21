# ASR 데이터셋 인수인계 (2026-05-04)

한국어 wav2vec2 음소(phoneme) 인식 모델 학습용 데이터셋이 `AI/data/`에 준비됨. 이 문서는 다음 작업자/에이전트가 **학습 코드 작성**을 시작하기 위해 알아야 할 것을 정리한다.

상세 데이터셋 빌드 기록은 `AI/data/dataset_build/HANDOFF.md` (gitignored sidecar) 참고. 이 문서는 그 요약 + AI 모듈에 통합하기 위한 안내.

---

## 1. 현재 상태

전처리 파이프라인은 **모두 끝났다**. 다음 산출물이 준비되어 있다:

| 산출물 | 경로 | 비고 |
|---|---|---|
| 통합 manifest (train/val/test) | `AI/data/dataset_build/artifacts/combined/manifest_*.jsonl` | 68,732 발화 |
| vocab | `AI/data/dataset_build/artifacts/combined/vocab.json` | 39 entries (`<pad>`, `<unk>`, `\|`, + 36 K-SAMPA 음소) |
| 음소 인벤토리 | `AI/data/dataset_build/artifacts/combined/phonemes.txt` | 36 K-SAMPA |
| split 요약 | `AI/data/dataset_build/artifacts/combined/split_summary.json` | speaker-disjoint 보장 |
| 서울 wav | `AI/data/dataset_build/artifacts/seoul_processed/wav/<spk>/*.wav` | 16kHz mono 16-bit, 46,012개 |
| Zeroth FLAC | `AI/data/zeroth_korean/{train,test}_data_01/003/<spk>/*.flac` | 16kHz mono, 22,720개 (원본 그대로 참조) |

검증 결과 (전 split):
- OOV 음소 0건
- 빈 phoneme 라인 0건
- speaker-disjoint (train/val/test 화자 중복 0)
- 매핑 정확도: 발화 일치 99.77%, PER 0.145% (서울 phoneme tier 기준)

### split 분포

| split | 발화 수 | seoul | zeroth | speakers |
|---|---:|---:|---:|---:|
| train | 58,235 | 37,951 | 20,284 | 127 |
| val   | 6,144 | 4,165  | 1,979  | 14  |
| test  | 4,353 | 3,896  | 457    | 14  |

> Zeroth 레코드에는 `duration` 필드가 없어 `split_summary.json`의 `duration_hours`는 서울 분량(약 23h)만 집계되어 있다. 학습엔 영향 없음 (런타임에 audio 로더가 길이 결정). 필요 시 `process_zeroth.py`에 `soundfile.info()` 추가로 보정 가능.

---

## 2. ★ 핵심 함정: wav 경로 해석 규칙

manifest의 `wav` 필드는 **두 코퍼스의 원본 경로 규칙을 그대로 보존**한다. 학습 데이터로더에서 반드시 `source` 필드로 분기해 prefix를 붙여야 한다.

| `source` | `wav` 필드 예시 | resolve prefix |
|---|---|---|
| `seoul`         | `wav/s01m16f1/xxx.wav`                          | `AI/data/dataset_build/artifacts/seoul_processed/` |
| `zeroth_korean` | `zeroth_korean/train_data_01/003/106/xxx.flac`  | `AI/data/` |

권장 해석 헬퍼:

```python
from pathlib import Path

DATA_ROOT = Path(__file__).resolve().parents[N] / "data"   # → AI/data
SEOUL_PREFIX = DATA_ROOT / "dataset_build/artifacts/seoul_processed"

def resolve_wav(rec: dict) -> Path:
    if rec["source"] == "seoul":
        return SEOUL_PREFIX / rec["wav"]
    return DATA_ROOT / rec["wav"]      # zeroth_korean
```

또는 학습 시작 전 한 번 절대경로로 변환한 새 manifest를 만들고 그걸로 학습하는 방법도 있다. 어느 쪽이든 `source` 분기를 잊으면 zeroth 또는 seoul 한쪽이 통째로 missing-file 에러를 낸다.

---

## 3. AI 모듈에 통합하는 작업 (다음 단계)

이 모듈은 `uv` workspace + Hydra 기반 모노레포다. ASR 학습을 위해 손볼 곳:

### 3.1 `packages/asr/`
- 현재: `src/bareun_asr/__init__.py`만 존재 (빈 패키지)
- 할 일:
  - `pyproject.toml`에 학습 의존성 추가: `torch`, `transformers`, `datasets`, `torchaudio`, `accelerate`, `jiwer` (PER 계산용) 등. `requires-python = ">=3.11,<3.12"` 그대로 두기 (Hydra 호환).
  - `bareun_asr/train.py`에 `train_entrypoint(cfg: DictConfig) -> None` 구현 — Hydra 디스패처(`scripts/train.py`)가 이 시그니처를 호출한다.
  - 데이터로더에서 §2 경로 규칙 적용.
  - `Wav2Vec2CTCTokenizer`는 `vocab.json` 그대로 로드 가능. `word_delimiter_token="|"`, `unk_token="<unk>"`, `pad_token="<pad>"`.

### 3.2 `configs/`
- `configs/module/asr.yaml` — 새로 작성 (현재 `tts.yaml`만 존재)
- `configs/model/wav2vec2_xlsr.yaml` — 권장 베이스: `kresnik/wav2vec2-large-xlsr-korean`
- `configs/dataset/korean_phoneme.yaml` (또는 `data/`) — manifest 경로/split 명시
- `scripts/train.py`는 이미 `module=<X>` 디스패처 골격이 있고 현재 `NotImplementedError`. `cfg.module == "asr"` 분기에서 `bareun_asr.train_entrypoint(cfg)` 호출하도록 채우면 됨.

### 3.3 학습 빠른 시작 (스니펫)

`AI/data/dataset_build/HANDOFF.md` §7에 HuggingFace `datasets` + `Wav2Vec2ForCTC` 패턴이 정리되어 있다. 그 코드를 그대로 가져와 §2의 경로 헬퍼를 끼워 넣고, `Trainer`만 구성하면 베이스라인이 돈다.

권장 베이스 모델 후보 (HANDOFF §7):
- `kresnik/wav2vec2-large-xlsr-korean` — 한국어 fine-tuned XLS-R (가장 무난)
- `facebook/wav2vec2-xls-r-300m` — 다국어 사전학습, 한국어 처음부터 fine-tune
- `facebook/wav2vec2-xls-r-1b` — 더 큰 모델 (GPU 메모리 충분 시)

예상 PER: 8~15%.

---

## 4. 환경 / 셋업

- **Python 3.11 고정** (Hydra 제약, [AI/pyproject.toml](../pyproject.toml) `requires-python`)
- 의존성: `uv sync` — 학습 추가 의존성은 `packages/asr/pyproject.toml`에 추가 후 `uv sync` 재실행
- 가상환경: `AI/.venv` (uv 관리)
- `make` 타겟: `setup`, `fmt`, `lint`, `test`, `train MODULE=asr ARGS="model=wav2vec2_xlsr"` ([AI/Makefile](../Makefile))
- pre-commit: ruff. `make setup`이 자동으로 install hook
- 추적: W&B (`tracking.backend=wandb`, [configs/config.yaml](../configs/config.yaml)). entity는 팀 계정 정해지면 채울 것.

GPU/CPU 환경:
- 호스트: 80 CPU / 1.5TB RAM / `/home`에 9.9TB 여유. GPU는 별도 확인 필요 (이번 작업에선 안 봄).
- 학습은 transformers `Trainer` + `accelerate` 표준 패턴이면 자동으로 GPU 잡음.

---

## 5. 데이터셋 빌드 스크립트 (재실행 필요 시)

전처리는 끝났지만 무언가 잘못되어 재실행이 필요하면 [`AI/data/dataset_build/scripts/`](../data/dataset_build/scripts/)에 모든 스크립트가 있다. 주요 것:

- `apply_g2p_to_zeroth.py` — Zeroth 한글 → K-SAMPA (g2pk2 + 매핑). 의존성: `g2pk2`, `jamo` (uv venv에 별도 설치 필요).
- `build_combined_manifest.py` — 서울+Zeroth manifest 합치고 speaker-disjoint split.
- `verify_step2.py`, `verify_mapping.py` — 검증 (옵션).
- `hangul_to_ksampa.py` — 한글 발음형 → K-SAMPA 매핑 함수 (단독으로도 import 가능).

상세 동작과 정책은 `AI/data/dataset_build/HANDOFF.md` §5, §6 참고.

---

## 6. 잔여 정리 (선택)

- `~/corpus_dataset/seoul_corpus/` (3.2GB, TextGrid+22kHz FLAC 원본) — 변환 끝났으므로 학습엔 불필요. 디스크 정리 시 삭제 가능.
- `AI/data/`는 `AI/.gitignore`의 `data/` 룰로 통째로 git 제외됨. wav/flac/manifest 모두 추적되지 않으니 안심.
- `AI/data/dataset_build/HANDOFF.md`도 gitignore 안쪽이라 커밋되지 않는다 — 그래서 이 요약본을 `docs/`에 따로 둠.

---

## 7. 빠른 점검 체크리스트

```bash
# manifest 라인 수
wc -l AI/data/dataset_build/artifacts/combined/manifest_*.jsonl
# 기대: train 58235, val 6144, test 4353

# vocab
python -c "import json; v=json.load(open('AI/data/dataset_build/artifacts/combined/vocab.json')); print(len(v))"
# 기대: 39

# wav 샘플 resolve 확인
python -c "
import json, os
ROOT='AI/data'
SP=os.path.join(ROOT,'dataset_build/artifacts/seoul_processed')
n=0
with open('AI/data/dataset_build/artifacts/combined/manifest_train.jsonl') as f:
    for line in f:
        if n>=5: break
        r=json.loads(line)
        p = os.path.join(SP, r['wav']) if r['source']=='seoul' else os.path.join(ROOT, r['wav'])
        print(r['source'], os.path.exists(p), p[-80:])
        n+=1
"
```

---

## 8. 출처

- 서울코퍼스 (KSSS, Korean Spontaneous Speech 2015) — 인간 라벨 음소
- Zeroth Korean (https://github.com/goodatlas/zeroth, CC-BY-4.0) — 한글 transcript → g2pk2 → K-SAMPA
- g2pk2 (https://github.com/Kyubyong/g2pK)

이전 워크스페이스: `~/corpus_dataset/` → `S14P31A302/AI/data/` (2026-05-04 이동).
