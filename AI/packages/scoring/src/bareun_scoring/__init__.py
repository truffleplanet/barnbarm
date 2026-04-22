"""Alignment + scoring (CTC forced align + GOP-AF).

Inputs: canonical phoneme seq (from G2P) and user audio + CTC logits (from ASR).
Outputs: per-phoneme GOP scores, error events, per-phoneme timestamps.
"""
