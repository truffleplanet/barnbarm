"""Stateless inference wrapper around a fine-tuned wav2vec2 phoneme checkpoint.

Public entry point for downstream consumers (BE/ai-service, demo server,
batch eval scripts). Owns the load-once / call-many lifecycle and emits
the canonical :class:`bareun_common.schemas.ASRResult` so service code
never has to reach into transformers internals.

Usage::

    from bareun_asr import PhonemeRecognizer

    rec = PhonemeRecognizer.from_checkpoint(
        checkpoint_dir="outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075",
        vocab_path="data/dataset_build/artifacts/combined/vocab.json",
        device="cpu",
    )
    result = rec.transcribe_path("some.wav")
    print(result.phoneme_tokens)         # ['c0', 'vv', 'nn', 'xx', ...]
    print(result.timestamps[0].start)    # 0.04 (seconds)
"""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Literal

import numpy as np
import torch
from transformers import (
    Wav2Vec2CTCTokenizer,
    Wav2Vec2FeatureExtractor,
    Wav2Vec2ForCTC,
    Wav2Vec2Processor,
)

from bareun_common.audio import (
    TARGET_SR,
    NormalizeMode,
    load_wav,
    normalize,
)
from bareun_common.logging_util import get_logger
from bareun_common.schemas import ASRResult, PhonemeTimestamp

from bareun_asr.decoding import (
    SPECIAL_TOKENS,
    ctc_greedy_decode_with_frames,
    emission_posteriors,
    greedy_argmax_with_onset_blank_penalty,
)
from bareun_asr.lm import PhonemeNgramLM

logger = get_logger(__name__)


@dataclass(frozen=True)
class TranscribeOptions:
    """Per-call options that aren't part of recognizer construction.

    Decoder selection
    -----------------
    ``decoder="greedy"`` (default)
        Standard CTC argmax collapse. Fast (~300 ms/4 s CPU), no LM required.

    ``decoder="beam+lm"``
        Prefix beam search with 4-gram phoneme LM rescoring (Stage 7).
        Requires ``PhonemeRecognizer`` to be constructed with an
        ``lm`` loaded via ``from_checkpoint(lm_path=...)``.  Raises
        ``ValueError`` at call time if the recognizer has no LM.
        Adds ~100–250 ms per 4-second utterance on CPU; gives ~0.35 pp
        PER improvement over greedy on the held-out test set.

    ``beam_width`` / ``top_k`` / ``lm_alpha`` / ``lm_beta``
        Passed through to :func:`bareun_asr.beam_decoding.prefix_beam_search`
        when ``decoder="beam+lm"``. Defaults match the Stage 7 evaluation
        settings (w=16, top_k=6, α=0.3, β=0.0).

    ``save_logits_to``
        Where to dump the (T, V) logits as a numpy file. ``None`` → skip.
        Independent of the decoder choice; scoring downstream sets this.
    """

    decoder: Literal["greedy", "beam+lm"] = "greedy"
    beam_width: int = 16
    top_k: int = 6
    lm_alpha: float = 0.3
    lm_beta: float = 0.0
    # Leading-onset blank penalty (greedy decoder only). Subtracts this value
    # from the CTC blank logit over the utterance-initial region so a short,
    # low-VOT onset stop (ㄱ/ㅋ/ㄲ etc.) that lost the argmax to blank can be
    # recovered — fixes the "가카"→"아카" leading-onset deletion. 0.0 (default)
    # = vanilla greedy, unchanged. ~1.0 recovers ~35% of leading-onset
    # deletions at ~+0.01pp PER (see scripts/sweep_blank_penalty.py). Ignored
    # when decoder="beam+lm" (the LM already handles this regime).
    onset_blank_penalty: float = 0.0
    # Number of frames after the first non-blank emission that the onset
    # penalty still applies to. Bounds the penalized region to the leading
    # onset; mid-utterance frames are untouched.
    onset_blank_window: int = 8
    # Where to dump the (T, V) logits as a numpy file. None → skip; the
    # ASRResult.logits_path will be empty. Scoring downstream needs them
    # so callers in that path should set this.
    save_logits_to: Path | None = None


@dataclass(frozen=True)
class TranscribeOutput:
    """Full per-call output for callers that need the raw model state.

    Returned by :meth:`PhonemeRecognizer.transcribe_full`. ``result`` is
    the same :class:`ASRResult` that ``transcribe()`` returns;
    ``logits`` and ``emission_frames`` give scoring code enough to
    compute GOP-style confidence on the canonical phoneme without going
    through disk. They're surfaced separately from ASRResult on purpose:
    ASRResult is a serializable Pydantic shape consumed by BE/FE and
    must stay JSON-friendly; ndarrays don't fit that contract.
    """

    result: "ASRResult"
    # Raw (T, V) CTC logits — pre-softmax. Scoring computes posteriors
    # itself so the diagnosis stays in lock-step with the model snapshot.
    logits: "np.ndarray"
    # Frame index of each non-special emission in `result.phoneme_tokens`.
    # Same length as `result.phoneme_tokens` and `result.phoneme_posteriors`.
    emission_frames: list[int]


class PhonemeRecognizer:
    """Wav2vec2 + CTC phoneme inference, kept thread-safely stateless.

    Construction loads the model + tokenizer + feature extractor once;
    :meth:`transcribe` only does the forward pass + CTC decode and is
    safe to call from multiple coroutines provided no one mutates the
    underlying tensors. (Pytorch's eager forward pass is not formally
    thread-safe, so callers needing concurrency should serialize via a
    lock or use ``torch.set_num_threads(1)`` and a process pool.)
    """

    # wav2vec2-large stride: 320 input samples per output frame at 16 kHz
    # → 0.02 s/frame. Override via constructor if a different backbone
    # changes the stride.
    DEFAULT_FRAME_STRIDE_SAMPLES = 320

    def __init__(
        self,
        model: Wav2Vec2ForCTC,
        processor: Wav2Vec2Processor,
        vocab: dict[str, int],
        *,
        device: str = "cpu",
        normalize_mode: NormalizeMode = "peak",
        sample_rate: int = TARGET_SR,
        frame_stride_samples: int = DEFAULT_FRAME_STRIDE_SAMPLES,
        vocab_version: str | None = None,
        model_id: str | None = None,
        lm: PhonemeNgramLM | None = None,
    ) -> None:
        self.model = model.to(device).eval()
        self.processor = processor
        self.vocab = vocab
        self.id2tok = {i: t for t, i in vocab.items()}
        self.blank_id = vocab["<pad>"]
        self.device = device
        self.normalize_mode = normalize_mode
        self.sample_rate = sample_rate
        self.frame_stride_samples = frame_stride_samples
        self.frame_stride_sec = frame_stride_samples / sample_rate
        # vocab_version goes into ASRResult so callers can fence on schema drift.
        self.vocab_version = vocab_version or f"k_sampa_{len(vocab)}"
        self.model_id = model_id
        # Optional 4-gram phoneme LM for beam+lm decoding (Stage 7).
        # None means greedy-only; beam+lm will raise ValueError if called.
        self.lm: PhonemeNgramLM | None = lm

    # ------------------------------------------------------------------
    # Construction
    # ------------------------------------------------------------------

    @classmethod
    def from_checkpoint(
        cls,
        checkpoint_dir: str | Path,
        vocab_path: str | Path,
        *,
        device: str = "cpu",
        normalize_mode: NormalizeMode = "peak",
        sample_rate: int = TARGET_SR,
        model_id: str | None = None,
        lm_path: str | Path | None = None,
    ) -> "PhonemeRecognizer":
        """Load a trained checkpoint + the canonical vocab.

        ``checkpoint_dir`` must contain ``config.json`` + weights
        (``model.safetensors`` or ``pytorch_model.bin``) +
        ``preprocessor_config.json``. The tokenizer is built from the
        external ``vocab_path`` (we don't ship vocab.json with checkpoints
        — see CLAUDE.md "ASR Dataset" + asr-handoff.md gotcha #2).

        ``lm_path`` — optional path to a :class:`bareun_asr.lm.PhonemeNgramLM`
        JSON snapshot (e.g. ``AI/outputs/stage7/phoneme_4gram_lm.json``).
        When provided, the LM is loaded at construction time and beam+lm
        decoding becomes available via
        ``transcribe(..., options=TranscribeOptions(decoder="beam+lm"))``.
        ``None`` (default) leaves the LM unset; only greedy decoding is
        possible until an LM is attached.
        """
        checkpoint_dir = Path(checkpoint_dir)
        vocab_path = Path(vocab_path)

        with vocab_path.open() as f:
            vocab: dict[str, int] = json.load(f)

        feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(str(checkpoint_dir))
        tokenizer = Wav2Vec2CTCTokenizer(
            str(vocab_path),
            unk_token="<unk>",
            pad_token="<pad>",
            word_delimiter_token="|",
        )
        processor = Wav2Vec2Processor(feature_extractor=feature_extractor, tokenizer=tokenizer)
        model = Wav2Vec2ForCTC.from_pretrained(str(checkpoint_dir))

        lm: PhonemeNgramLM | None = None
        if lm_path is not None:
            lm = PhonemeNgramLM.load(lm_path)
            logger.info("PhonemeNgramLM loaded from %s (order=%d)", lm_path, lm.order)

        return cls(
            model=model,
            processor=processor,
            vocab=vocab,
            device=device,
            normalize_mode=normalize_mode,
            sample_rate=sample_rate,
            model_id=model_id,
            lm=lm,
        )

    # ------------------------------------------------------------------
    # Inference
    # ------------------------------------------------------------------

    def transcribe_full(
        self,
        audio: np.ndarray,
        *,
        sample_rate: int | None = None,
        options: TranscribeOptions | None = None,
    ) -> TranscribeOutput:
        """Run :meth:`transcribe` but also return raw logits + emission frames.

        Use when you need to compute scoring (GOP-style canonical
        posterior at the same frame an emission landed on). The caller
        gets the same :class:`ASRResult` plus the (T, V) logit matrix
        and the frame index for each retained phoneme token.
        """
        result, logits_np, kept_frames = self._transcribe_impl(
            audio, sample_rate=sample_rate, options=options
        )
        return TranscribeOutput(
            result=result, logits=logits_np, emission_frames=kept_frames
        )

    def transcribe(
        self,
        audio: np.ndarray,
        *,
        sample_rate: int | None = None,
        options: TranscribeOptions | None = None,
    ) -> ASRResult:
        """Run a single waveform through the model.

        ``audio`` must already be mono float32. ``sample_rate`` defaults
        to ``self.sample_rate``; mismatched SR raises rather than
        silently resamples (we want the caller to be explicit about
        format conversions, matching training).
        """
        result, _logits, _frames = self._transcribe_impl(
            audio, sample_rate=sample_rate, options=options
        )
        return result

    def _transcribe_impl(
        self,
        audio: np.ndarray,
        *,
        sample_rate: int | None = None,
        options: TranscribeOptions | None = None,
    ) -> tuple[ASRResult, np.ndarray, list[int]]:
        """Shared body for :meth:`transcribe` and :meth:`transcribe_full`.

        Returns ``(result, logits_np, kept_frames)`` where ``kept_frames``
        is the per-token emission frame list, filtered to non-special
        tokens in lock-step with ``result.phoneme_tokens``.
        """
        sr = sample_rate if sample_rate is not None else self.sample_rate
        if sr != self.sample_rate:
            raise ValueError(
                f"audio sample rate {sr} != recognizer's {self.sample_rate}; "
                "resample on the caller side"
            )
        if audio.ndim != 1:
            raise ValueError(f"expected 1D mono waveform, got shape {audio.shape}")

        opts = options or TranscribeOptions()
        # utterance-unit entry log — duration_s lets operators correlate
        # with audio_norm/posterior outliers without dumping the buffer.
        audio_len_samples = int(len(audio))
        audio_duration_s = round(audio_len_samples / float(self.sample_rate), 3)
        t_start = time.time()
        logger.info(
            "asr.transcribe start",
            extra={
                "audio_duration_s": audio_duration_s,
                "audio_samples": audio_len_samples,
                "sample_rate": int(self.sample_rate),
                "device": str(self.device),
            },
        )

        audio_norm = normalize(audio, self.normalize_mode)

        inputs = self.processor(
            audio_norm,
            sampling_rate=self.sample_rate,
            return_tensors="pt",
            padding=True,
        )
        input_values = inputs.input_values.to(self.device)

        with torch.no_grad():
            logits = self.model(input_values).logits

        # logits: (1, T, V)
        logits_np = logits[0].detach().cpu().float().numpy()

        if opts.decoder == "beam+lm":
            # Beam search + LM rescoring (Stage 7). Requires self.lm.
            if self.lm is None:
                raise ValueError(
                    "decoder='beam+lm' requested but PhonemeRecognizer has no LM loaded. "
                    "Pass lm_path=... to from_checkpoint() to enable LM rescoring."
                )
            from bareun_asr.beam_decoding import beam_decode

            token_ids = beam_decode(
                logits_np,
                blank_id=self.blank_id,
                id2tok=self.id2tok,
                beam_width=opts.beam_width,
                lm=self.lm,
                alpha=opts.lm_alpha,
                beta=opts.lm_beta,
                top_k=opts.top_k,
            )
            # beam_decode returns a flat token-id list with no per-token frame
            # info — we approximate frame positions via greedy argmax timing so
            # timestamps are best-effort (same quality as plain greedy).
            pred_ids = logits_np.argmax(axis=-1)
            ((greedy_ids, greedy_frames),) = ctc_greedy_decode_with_frames(
                [pred_ids], blank_id=self.blank_id
            )
            # Build a greedy-frame lookup: token_id → list of frames where it
            # appeared in greedy output.  Used to assign plausible frame stamps
            # to beam tokens that also appeared in greedy; otherwise fall back.
            from collections import defaultdict

            greedy_frame_map: dict[int, list[int]] = defaultdict(list)
            for tid, frm in zip(greedy_ids, greedy_frames, strict=True):
                greedy_frame_map[tid].append(frm)
            greedy_usage: dict[int, int] = defaultdict(int)  # how many times consumed

            frames: list[int] = []
            for tid in token_ids:
                avail = greedy_frame_map.get(tid, [])
                used = greedy_usage[tid]
                if used < len(avail):
                    frames.append(avail[used])
                    greedy_usage[tid] += 1
                else:
                    # Token appeared in beam result but not at this position in
                    # greedy — interpolate linearly by position in the sequence.
                    T = int(logits_np.shape[0])
                    pos = len(frames)
                    frames.append(int(T * pos / max(len(token_ids), 1)))

            logger.info(
                "asr.transcribe beam+lm selected",
                extra={
                    "beam_width": opts.beam_width,
                    "lm_alpha": opts.lm_alpha,
                    "lm_beta": opts.lm_beta,
                    "top_k": opts.top_k,
                    "token_count": len(token_ids),
                },
            )
        else:
            # Default: greedy CTC argmax. ``onset_blank_penalty=0.0`` (the
            # default) reproduces the original argmax bit-for-bit; a positive
            # value applies a leading-onset blank penalty to recover dropped
            # onset stops (가카→아카 fix). See decoding.py for the rationale.
            pred_ids = greedy_argmax_with_onset_blank_penalty(
                logits_np,
                self.blank_id,
                penalty=opts.onset_blank_penalty,
                onset_window=opts.onset_blank_window,
            )
            ((token_ids, frames),) = ctc_greedy_decode_with_frames(
                [pred_ids], blank_id=self.blank_id
            )

        timestamps = self._frames_to_timestamps(token_ids, frames, audio_len=len(audio_norm))

        # Posteriors are computed against ALL emissions (including specials),
        # then filtered down in the same pass that builds phoneme_tokens so
        # the lists stay length-aligned.
        all_posteriors = emission_posteriors(logits_np, token_ids, frames)
        kept_tokens: list[str] = []
        kept_posteriors: list[float] = []
        kept_frames: list[int] = []
        for tok_id, frame_idx, post in zip(
            token_ids, frames, all_posteriors, strict=True
        ):
            tok = self.id2tok[int(tok_id)]
            if tok in SPECIAL_TOKENS:
                continue
            kept_tokens.append(tok)
            kept_posteriors.append(post)
            kept_frames.append(int(frame_idx))

        logits_path_str = ""
        if opts.save_logits_to is not None:
            opts.save_logits_to.parent.mkdir(parents=True, exist_ok=True)
            np.save(opts.save_logits_to, logits_np)
            logits_path_str = str(opts.save_logits_to)

        result = ASRResult(
            phoneme_tokens=kept_tokens,
            logits_path=logits_path_str,
            timestamps=timestamps,
            vocab_version=self.vocab_version,
            phoneme_posteriors=kept_posteriors,
        )

        # utterance-unit exit log — emit summary stats only (no token list).
        elapsed_ms = int((time.time() - t_start) * 1000)
        mean_posterior = (
            round(float(sum(kept_posteriors) / len(kept_posteriors)), 3)
            if kept_posteriors
            else None
        )
        logger.info(
            "asr.transcribe done",
            extra={
                "phoneme_count": len(kept_tokens),
                "frames": int(logits_np.shape[0]),
                "mean_posterior": mean_posterior,
                "elapsed_ms": elapsed_ms,
                "audio_duration_s": audio_duration_s,
                "logits_saved": bool(logits_path_str),
            },
        )
        return result, logits_np, kept_frames

    def transcribe_path(
        self,
        path: str | Path,
        *,
        options: TranscribeOptions | None = None,
    ) -> ASRResult:
        """Convenience: load a wav off disk + run transcribe()."""
        audio, sr = load_wav(path, target_sr=self.sample_rate)
        return self.transcribe(audio, sample_rate=sr, options=options)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _frames_to_timestamps(
        self,
        token_ids: list[int],
        frames: list[int],
        audio_len: int,
    ) -> list[PhonemeTimestamp]:
        """Greedy alignment: each emission's start = frame_index * stride;
        end = next emission's start (or end-of-audio for the last one).

        This is *not* a Viterbi forced alignment — it just labels the
        frame at which the argmax first picked up the new token. Good
        enough for UI highlighting; scoring should re-align via the
        saved logits if it needs frame-accurate boundaries.
        """
        out: list[PhonemeTimestamp] = []
        end_sec = audio_len / self.sample_rate
        for i, (tok_id, frame_idx) in enumerate(zip(token_ids, frames, strict=True)):
            tok = self.id2tok[int(tok_id)]
            if tok in SPECIAL_TOKENS:
                continue
            start = float(frame_idx * self.frame_stride_sec)
            if i + 1 < len(frames):
                end = float(frames[i + 1] * self.frame_stride_sec)
            else:
                end = float(end_sec)
            out.append(PhonemeTimestamp(phoneme=tok, start=start, end=end))
        return out

    # Convenience: how many ms a forward pass took, for callers that
    # don't have a wallclock at hand. Currently we surface it via the
    # CLI / demo-server only; ASRResult schema doesn't carry latency.
    def warmup(self, n_samples: int = 16_000) -> int:
        """Run one dummy forward to JIT-compile + load weights into the
        device, returning the wall-time in milliseconds. Useful in
        service startup so the first real request doesn't pay the cost.
        """
        dummy = np.zeros(n_samples, dtype=np.float32)
        t0 = time.time()
        self.transcribe(dummy)
        return int((time.time() - t0) * 1000)
