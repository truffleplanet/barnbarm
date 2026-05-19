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
datasets:
- custom
metrics:
- wer
base_model: kresnik/wav2vec2-large-xlsr-korean
model-index:
- name: bareun-wav2vec2-korean-phoneme-v1
  results:
  - task:
      type: automatic-speech-recognition
      name: Phoneme Recognition (K-SAMPA)
    metrics:
    - type: phoneme_error_rate
      value: 4.24
      name: Validation PER (overall)
---

# bareun-wav2vec2-korean-phoneme-v1

Korean phoneme-level ASR model for pronunciation assessment (바른발음 프로젝트).  
Fine-tuned from `kresnik/wav2vec2-large-xlsr-korean` using K-SAMPA phoneme labels; optimized for per-phoneme error analysis needed in L2 Korean pronunciation coaching.

HuggingFace repo: https://huggingface.co/seunghun9927/bareun-wav2vec2-korean-phoneme-v1 (private)

---

## Model Description

| Item | Detail |
|---|---|
| Architecture | Wav2Vec2-Large XLSR (CTC head) |
| Base model | `kresnik/wav2vec2-large-xlsr-korean` |
| Output vocabulary | 39 K-SAMPA Korean phonemes + `<pad>`, `<unk>`, `\|` |
| Task | Phoneme-level CTC ASR (K-SAMPA) |
| Training framework | HuggingFace Transformers 4.57.3 |
| Feature encoder | Frozen during fine-tuning |

---

## Evaluation Results

### Overall (Validation set, N=6,144)

| Metric | Value |
|---|---|
| **val PER (overall)** | **4.24%** |
| eval_loss | 0.245 |
| Speaker PER p50 | 1.54% |
| Speaker PER p95 | 10.62% |

### Stratified by Source × Tier

| Source | Tier | PER |
|---|---|---|
| zeroth_korean | overall | 1.67% |
| zeroth_korean | clean | 1.67% |
| zeroth_korean | mid | 0.98% |
| seoul | overall | 9.48% |
| seoul | clean | 10.87% |
| seoul | mid | 9.13% |
| seoul | noisy | 8.76% |

> **Note:** zeroth_korean (read-speech, studio) and seoul (broadcast/field recording) are in disjoint audio quality regimes. Stratified evaluation is essential for fair comparison.

---

## Training Details

### Data

| Source | Type | Language | Split ratio |
|---|---|---|---|
| Seoul Corpus | Native Korean (broadcast/field) | L1 KO | 60% (weight 1) |
| Zeroth Korean | Native Korean (read-speech) | L1 KO | ~60% (weight 2)* |
| AIHub L2 Korean (Vietnamese) | L2 Korean learner speech | L2 KO/VI | 40% (weight 1) |

*Zeroth Korean weight doubled relative to Seoul to compensate for smaller corpus size.

- Train: 58,235 utterances | Val: 6,144 utterances | Test: 4,353 utterances
- Splits are speaker-disjoint
- AIHub L2 data used under **research-only license** (see License section)

### Hyperparameters

| Parameter | Value |
|---|---|
| Learning rate | 1e-4 |
| LR scheduler | Cosine with warmup |
| Warmup ratio | 10% |
| Epochs | 5 |
| Per-device batch size (train) | 8 |
| Per-device batch size (eval) | 16 |
| Gradient accumulation | 1 |
| Mixed precision | fp16 |
| Feature encoder | Frozen |
| SpecAugment | Disabled |
| Max audio duration | 12s |
| Preprocessing | Peak normalization |

### Training Environment

| Item | Detail |
|---|---|
| GPU | NVIDIA V100 32GB (1x) |
| Training time | ~7 hours 41 minutes |
| Global steps | 75,495 |
| Best checkpoint | Step 75,495 (epoch 5) |
| W&B run | `vi-mix-stage3-balanced-20260519` (entity: `kangseunghun9927-sw-`, project: `barnbarm`) |

---

## Vocabulary (K-SAMPA, 39 phonemes)

```json
{
  "k0": "평파열음 ㄱ",  "kk": "경음 ㄲ",  "kh": "격음 ㅋ",
  "t0": "평파열음 ㄷ",  "tt": "경음 ㄷ",  "th": "격음 ㅌ",
  "p0": "평파열음 ㅂ",  "pp": "경음 ㅃ",  "ph": "격음 ㅍ",
  "c0": "평파찰음 ㅈ",  "cc": "경음 ㅉ",  "ch": "격음 ㅊ",
  "s0": "평마찰음 ㅅ",  "ss": "경음 ㅆ",  "hh": "마찰음 ㅎ",
  "nn": "비음 ㄴ",      "mm": "비음 ㅁ",  "ng": "비음 ㅇ",
  "ll": "유음 ㄹ",
  "aa": "ㅏ", "ee": "ㅔ/ㅐ", "ii": "ㅣ", "oo": "ㅗ", "uu": "ㅜ",
  "vv": "ㅓ", "xx": "ㅡ",
  "ya": "ㅑ", "ye": "ㅖ/ㅒ", "yo": "ㅛ", "yu": "ㅠ", "yv": "ㅕ",
  "wa": "ㅘ", "we": "ㅞ/ㅙ", "wi": "ㅟ", "wv": "ㅝ",
  "xi": "ㅢ"
}
```

Special tokens: `<pad>` (0), `<unk>` (1), `|` (2, word boundary)

---

## Usage Example

```python
import torch
import librosa
from transformers import Wav2Vec2ForCTC, Wav2Vec2CTCTokenizer, Wav2Vec2FeatureExtractor

# Load model
repo_id = "seunghun9927/bareun-wav2vec2-korean-phoneme-v1"

tokenizer = Wav2Vec2CTCTokenizer.from_pretrained(repo_id)
feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(repo_id)
model = Wav2Vec2ForCTC.from_pretrained(repo_id)
model.eval()

def transcribe_phonemes(audio_path: str) -> str:
    """
    Returns space-separated K-SAMPA phoneme sequence.
    Example: "aa nn nn ii oo nn hh aa ss ee ii ii"
    """
    audio, sr = librosa.load(audio_path, sr=16000)
    inputs = feature_extractor(
        audio,
        sampling_rate=16000,
        return_tensors="pt",
        padding=True
    )
    with torch.no_grad():
        logits = model(**inputs).logits
    predicted_ids = torch.argmax(logits, dim=-1)
    transcription = tokenizer.batch_decode(predicted_ids)
    return transcription[0]

# Example
result = transcribe_phonemes("your_audio_16k.wav")
print(result)  # e.g., "aa nn nn ii oo nn hh aa ss ee ii ii"
```

### RunPod / Production (speech-worker)

```python
# In speech-worker (FastAPI), use with:
# MODEL_CHECKPOINT = "seunghun9927/bareun-wav2vec2-korean-phoneme-v1"

from transformers import Wav2Vec2Processor, Wav2Vec2ForCTC

processor = Wav2Vec2Processor.from_pretrained(MODEL_CHECKPOINT)
model = Wav2Vec2ForCTC.from_pretrained(MODEL_CHECKPOINT)
model.to("cuda")
model.eval()
```

---

## Intended Use

- **Primary**: Korean pronunciation assessment for L2 learners (바른발음 앱)
- **Input**: 16kHz mono WAV/PCM audio, up to ~12 seconds
- **Output**: K-SAMPA phoneme sequence (space-separated)
- **Downstream**: GOP (Goodness of Pronunciation) scoring, phoneme-level feedback

## Limitations

- Trained on native Korean + L2 Vietnamese speakers; other L1 backgrounds may show higher error rates
- Seoul corpus is broadcast/field audio — microphone/codec quality affects performance
- Not intended for general Korean ASR (grapheme-level) — output is K-SAMPA phoneme labels only
- Maximum tested input duration: 12 seconds

---

## License

**Research Only.**

This model was fine-tuned using data from:

1. **Seoul Corpus** — NIKL (국립국어원), research use permitted
2. **Zeroth Korean** — Apache 2.0
3. **AIHub L2 Korean (Vietnamese accent)** — AIHub research-only license. Commercial use prohibited without separate agreement.

Due to the AIHub training data, **this model is licensed for research and non-commercial use only**.  
For commercial licensing inquiries, contact the AIHub data provider.

---

## Citation

```bibtex
@misc{bareun-asr-v1-2026,
  title  = {bareun-wav2vec2-korean-phoneme-v1: K-SAMPA Phoneme ASR for Korean Pronunciation Assessment},
  author = {Seunghun Kang and Team Vocalo},
  year   = {2026},
  url    = {https://huggingface.co/seunghun9927/bareun-wav2vec2-korean-phoneme-v1}
}
```
