"""Phoneme ASR (wav2vec2 XLS-R).

Input: 16 kHz mono float32 waveform.
Outputs: phoneme token sequence, per-frame CTC logits, per-phoneme timestamps.

Public surface for downstream consumers (BE/ai-service, demo server,
batch eval scripts):

    from bareun_asr import PhonemeRecognizer, TranscribeOptions

The training entry point (``bareun_asr.train.train_entrypoint``) is
imported separately because pulling it lazily avoids dragging the HF
Trainer + datasets stack into inference workloads.
"""

from bareun_asr.forced_align import ctc_forced_align
from bareun_asr.inference import PhonemeRecognizer, TranscribeOptions

__all__ = ["PhonemeRecognizer", "TranscribeOptions", "ctc_forced_align"]
