---
language:
- ko
license: other
license_name: research-only
tags:
- speech
- audio
- automatic-speech-recognition
- wav2vec2
- korean
- phoneme
- ctc
- pronunciation-assessment
- multilingual-l2
datasets:
- custom
metrics:
- per
base_model: kresnik/wav2vec2-large-xlsr-korean
model-index:
- name: bareun-wav2vec2-korean-phoneme-v2
  results:
  - task:
      type: automatic-speech-recognition
      name: Phoneme Recognition (K-SAMPA)
    metrics:
    - type: phoneme_error_rate
      value: 4.13
      name: Validation PER (overall, native val)
---

# bareun-wav2vec2-korean-phoneme-v2

Korean phoneme-level ASR model for L2 pronunciation assessment (바른발음 프로젝트) — **현재 배포(production) 모델**.
Fine-tuned from `kresnik/wav2vec2-large-xlsr-korean` with K-SAMPA phoneme labels. v2는 native 한국어(Seoul/Zeroth)에 **AIHub L2 다국어(VI/ZH/JA)** 발화를 더해 학습하여, 외국인 학습자 발음 분포에 대한 강건성을 높인 버전이다.

> **License: Research Only / Non-Commercial.** 학습에 AIHub 연구 전용 데이터가 포함되어 모델·파이프라인 전체가 비상업 용도로 제한된다 (아래 License 절 참조).

---

## Model Description

| Item | Detail |
|---|---|
| Architecture | Wav2Vec2-Large XLSR (CTC head) |
| Base model | `kresnik/wav2vec2-large-xlsr-korean` (Apache-2.0) |
| Output vocabulary | 39 K-SAMPA Korean phonemes + `<pad>`, `<unk>`, `\|` (`../../eval-artifacts/dataset-meta/vocab.json`) |
| Task | Phoneme-level CTC ASR (K-SAMPA) |
| Feature encoder | Frozen during fine-tuning |

---

## Evaluation Results

### Overall (Validation set, N=6,144, native Seoul+Zeroth)

| Metric | v2 (배포) | v1 | stage3 (native-only) |
|---|---|---|---|
| **val PER (overall)** | **4.13%** | 4.24% | 4.63% |
| eval_loss | 0.242 | 0.245 | 0.247 |
| PER (seoul) | 9.56% | 9.48% | 10.80% |
| PER (zeroth_korean) | 1.46% | 1.67% | 1.60% |

> v2는 다국어 L2 데이터를 추가하고도 native(seoul/zeroth) PER 회귀 없이 overall PER을 개선했다. 평가셋은 native validation으로 고정하여 버전 간 비교 가능성을 유지했다. L2 성능은 별도 매처 recall / AIHub L2 평가로 측정한다(`../eval/matcher-recall-summary.md`).

### Stratified by Source × Tier (v2)

| Source | Tier | PER |
|---|---|---|
| zeroth_korean | overall | 1.46% |
| zeroth_korean | clean | 1.47% |
| zeroth_korean | mid | 0.61% |
| seoul | overall | 9.56% |
| seoul | clean | 10.77% |
| seoul | mid | 9.25% |
| seoul | noisy | 8.92% |

> zeroth_korean(read-speech, studio)과 seoul(broadcast/field)은 음향 품질 regime이 달라 stratified 평가가 필수다.

---

## Training Data

| Source | Type | L1 | Mix(train) |
|---|---|---|---|
| Seoul Corpus | Native (broadcast/field) | KO | 21.4% (weight 1) |
| Zeroth Korean | Native (read-speech) | KO | 22.9% (weight 2) |
| AIHub L2 (asia v4) | L2 learner | VI 등 | 8.6% (weight 1) |
| AIHub L2 (cnjp v4) | L2 learner | ZH/JA | 9.4% (weight 1) |
| AIHub L2 (aihub505) | L2 learner | VI/ZH/JA 등 | 37.8% (weight 1) |

- 총 학습 ≈ 177,519 utterances, native:L2 ≈ 44:56
- K-SAMPA 학습 입력은 L1 ∈ {VI, ZH, JA} 필터 (g2pk2 → K-SAMPA 변환)
- Splits는 speaker-disjoint. 데이터 카탈로그·통계: `../datasets/aihub-dataset-summary.md`, `../datasets/data-inventory.md`
- AIHub L2 데이터는 **research-only license** (아래 License 절 참조)

---

## Hyperparameters

| Parameter | Value |
|---|---|
| Learning rate | 1e-4 |
| LR scheduler | Linear with warmup |
| Warmup ratio | 10% |
| Epochs | 5 |
| Per-device batch size (train) | 8 |
| Gradient accumulation | 1 |
| Mixed precision | fp16 |
| Feature encoder | Frozen |
| Preprocessing | Peak normalization |
| Max audio duration | 12s |
| Best checkpoint | global step 110,950 (epoch 5) |

### Training Environment

| Item | Detail |
|---|---|
| GPU | NVIDIA V100 32GB (1x) |
| W&B run | `asr-v2-multilingual-20260519` (entity `kangseunghun9927-sw-`, project `barnbarm`) |

---

## Version History

| 버전 | 학습 데이터 | val PER | 비고 |
|---|---|---|---|
| **v2 (배포)** | Native + AIHub L2 다국어 (VI/ZH/JA: asia/cnjp + aihub505) | **4.13%** | 현재 production |
| v1 | Native + AIHub L2 (VI) | 4.24% | vi-mix-stage3-balanced |
| stage3 | Native only (Seoul + Zeroth) | 4.63% | 다국어 적응 전 |

---

## Intended Use

- **Primary**: Korean pronunciation assessment for L2 learners (바른발음 앱)
- **Input**: 16kHz mono WAV/PCM audio, up to ~12 seconds
- **Output**: K-SAMPA phoneme sequence (space-separated)
- **Downstream**: GOP (Goodness of Pronunciation) scoring, phoneme-level L1-aware feedback

## Limitations

- 학습 L1은 VI/ZH/JA 중심 — 그 외 L1 배경은 오류율이 높을 수 있음
- Seoul corpus는 broadcast/field 오디오 — 마이크/코덱 품질이 성능에 영향
- 일반 한국어(grapheme-level) ASR 용도 아님 — 출력은 K-SAMPA 음소 라벨
- Max tested input duration: 12초

## License

**Research Only / Non-Commercial.**

This model was fine-tuned using:

1. **Seoul Corpus** (Korean Corpus of Spontaneous Speech) — NRF-2012S1A5A2A03034027 지원 연구 데이터, 연구 목적 사용
2. **Zeroth Korean** — CC BY 4.0
3. **AIHub 외국인 한국어 발화 음성 (VI/ZH/JA)** — AIHub 연구 전용(research-only) 라이센스. 상업적 이용 금지(별도 협의 필요)

AIHub 학습 데이터로 인해 **본 모델은 연구·비상업 용도로만 사용 가능**하다. 상업적 라이센싱은 AIHub 데이터 제공자에게 문의해야 한다.

---

## Citation

```bibtex
@misc{bareun-asr-v2-2026,
  title  = {bareun-wav2vec2-korean-phoneme-v2: Multilingual-L2-adapted K-SAMPA Phoneme ASR for Korean Pronunciation Assessment},
  author = {Seunghun Kang and Team Vocalo},
  year   = {2026}
}
```
