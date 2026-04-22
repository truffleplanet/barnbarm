"""Phoneme ASR (wav2vec2 XLS-R).

Input: 16 kHz mono float32 waveform.
Outputs: phoneme token sequence, per-frame CTC logits, per-phoneme timestamps.
"""
