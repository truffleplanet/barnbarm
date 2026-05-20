"""speech-worker configuration.

Production target is **RunPod Pod + Kafka**. Only Kafka transport is
shipped; the model loads once at startup and a single consumer drives
the pipeline. Earlier branches carried http/serverless transports — they
were removed when Pod-only was confirmed.
"""

from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=("../../.env", "../.env", ".env"),
        env_file_encoding="utf-8",
        env_ignore_empty=True,
        extra="ignore",
    )

    # ---- Kafka (mirrors mock-ai-worker) ----
    kafka_bootstrap_servers: str = Field(
        default="kafka:9092",
        validation_alias=AliasChoices(
            "KAFKA_BOOTSTRAP_SERVERS",
            "DEV_KAFKA_BOOTSTRAP_SERVERS",
            "LOCAL_KAFKA_BOOTSTRAP_SERVERS",
        ),
    )
    kafka_speech_request_topic: str = Field(
        default="speech_request", alias="KAFKA_SPEECH_REQUEST_TOPIC"
    )
    kafka_speech_response_topic: str = Field(
        default="speech_response", alias="KAFKA_SPEECH_RESPONSE_TOPIC"
    )
    # speech-worker stays in its own consumer group so it won't conflict
    # with mock-ai-worker when both are running (mock should opt out of
    # speech via MOCK_SPEECH_ENABLED=false).
    kafka_group_id: str = Field(default="speech-worker-group", alias="KAFKA_GROUP_ID")
    kafka_auto_offset_reset: str = Field(
        default="earliest", alias="KAFKA_AUTO_OFFSET_RESET"
    )

    # ---- Health endpoint (FastAPI /actuator/health for orchestrator probes) ----
    health_port: int = Field(default=8002, alias="HEALTH_PORT")

    # ---- Model paths (mounted by deployer) ----
    # Local default mirrors the repo layout; Docker overrides via env.
    model_checkpoint_dir: str = Field(
        default="../../AI/outputs/2026-05-07/10-51-08/checkpoints/checkpoint-49075",
        alias="MODEL_CHECKPOINT_DIR",
    )
    model_vocab_path: str = Field(
        default="../../AI/data/dataset_build/artifacts/combined/vocab.json",
        alias="MODEL_VOCAB_PATH",
    )
    # "cpu" or "cuda" or "cuda:0". Auto-detect when "auto".
    model_device: str = Field(default="auto", alias="MODEL_DEVICE")
    # Optional path to a PhonemeNgramLM JSON snapshot for Stage 7 beam+LM decoding.
    # None (default) → greedy-only. Set MODEL_LM_PATH to enable:
    #   e.g. MODEL_LM_PATH=/app/models/phoneme_4gram_lm.json
    # Pass to PhonemeRecognizer.from_checkpoint(lm_path=settings.decoder_lm_path)
    # then use TranscribeOptions(decoder="beam+lm") on diagnosis paths.
    decoder_lm_path: Path | None = Field(default=None, alias="MODEL_LM_PATH")
    # Decoder mode toggle. "auto" (default) = beam+lm when LM is loaded,
    # greedy otherwise. "greedy" forces greedy regardless of LM presence.
    # Env: DECODER_MODE=greedy | auto
    # Stage 7 winner: alpha=0.3, beam=16 (baked into TranscribeOptions defaults).
    decoder_mode: Literal["greedy", "auto"] = Field(
        default="auto", alias="DECODER_MODE"
    )
    # Leading-onset blank penalty for the greedy decoder (LM-free onset-deletion
    # fix). Subtracts this value from the CTC blank logit over the utterance-
    # initial region so a short low-VOT onset stop (ㄱ/ㅋ/ㄲ etc.) that lost the
    # argmax to blank is recovered — the "가카"→"아카" leading-ㄱ deletion. Only
    # applies when the greedy decoder runs (decoder_mode="greedy", or "auto"
    # with no LM loaded); ignored under beam+lm. Default 0.0 = vanilla greedy,
    # bit-for-bit unchanged. Recommended ~1.0 (recovers ~35% of leading-onset
    # deletions at ~+0.01pp PER on val; see AI/docs/asr-onset-deletion-2026-05-20.md
    # and AI/packages/asr/scripts/sweep_blank_penalty.py).
    # Env: ONSET_BLANK_PENALTY=1.0
    onset_blank_penalty: float = Field(
        default=0.0, alias="ONSET_BLANK_PENALTY"
    )
    # Frames after the first non-blank emission that the onset penalty still
    # covers. Bounds the penalized window to the leading onset. Env: ONSET_BLANK_WINDOW.
    onset_blank_window: int = Field(default=8, alias="ONSET_BLANK_WINDOW")

    # ---- Pipeline defaults ----
    # Feedback surface policy. Controls which diagnosed phoneme errors become
    # user-facing feedback messages / highlights / drills.
    #
    # History:
    #   WS1  promoted default "l1_only" → "l1_plus_process" because the L1
    #        matcher had only 14% recall; without process-level surfacing learners
    #        saw nothing for ~86% of mismatched utterances.
    #   B-2  L1 threshold sweep (2026-05-19) tightened the default to "l1_only"
    #        after the matcher recall rose to 71–79%, on the FP-defense rationale.
    #   2026-05-19 (Track C) — sweep's FP signal came from a native-baseline that
    #        wasn't representative of the production learner mix. Filtering by L1
    #        match alone hid the universal process / generic diagnoses the original
    #        "wav2vec2 + g2pk2 rule-based" comparison was meant to expose. We now
    #        run **wording-branching** instead of binary filtering: every diagnosed
    #        error is eligible to surface, but ``bareun_feedback.builder`` picks
    #        L1-specific phrasing only when an L1 signature attaches and falls
    #        back to a universal (PhonologicalProcess / Domain×Form) message
    #        otherwise. The binary filter remains as an env-var-tunable safety
    #        valve for QA / rollback.
    #
    # Decision: default restored to "all". Override with env var SURFACE_POLICY
    # to test other values without redeploying:
    #   SURFACE_POLICY=l1_plus_process  (legacy WS1 behaviour — L1 + process)
    #   SURFACE_POLICY=l1_only          (B-2 conservative behaviour — L1 matches only)
    surface_policy: Literal["l1_only", "l1_plus_process", "all"] = Field(
        default="all", alias="SURFACE_POLICY"
    )
    # Learner L1 fallback when the request doesn't supply one. None disables
    # L1 attach (process/generic still surface under l1_plus_process/all).
    default_l1: str | None = Field(default=None, alias="DEFAULT_L1")

    # ---- Reading gate (P6 — Part 0 of phoneme diagnosis) ----
    # When READING_GATE_ENABLED=true the pipeline loads a small faster-whisper
    # model at startup and runs it before phoneme diagnosis.  Utterances where
    # the learner mumbled, said something off-script, or produced a restart/
    # filler are intercepted here and returned as reading_performance /
    # audio_off_script notices without running the expensive wav2vec2 path.
    #
    # faster-whisper model size: "tiny" (~150MB) or "small" (~500MB).
    # "tiny" is recommended for CPU-only interactive latency (~1-2s for 5s audio).
    # Model files are downloaded on first use (HuggingFace cache) — for
    # production images, pre-cache them during image build.
    reading_gate_enabled: bool = Field(default=False, alias="READING_GATE_ENABLED")
    reading_gate_whisper_model: str = Field(
        default="tiny", alias="READING_GATE_WHISPER_MODEL"
    )
    # Beam size for reading-gate Whisper decoding.  1 = greedy (fastest);
    # 5 is the faster-whisper default.  For gate purposes (content classification
    # not transcription quality) beam=1 is fine and saves ~30%.
    reading_gate_whisper_beam_size: int = Field(
        default=1, alias="READING_GATE_WHISPER_BEAM_SIZE"
    )

    # ---- Diagnosis calibration knobs (WS1) ----
    # Both env-overridable so WS6 can sweep without redeploying. The
    # pipeline reads these and (when non-None) forwards them to
    # ``bareun_scoring.diagnose_utterance`` as explicit kwargs. ``None``
    # means "use the bareun_scoring default" — and that default itself
    # respects the ``BAREUN_*`` environment variables read inside
    # AI/packages/scoring/.../diagnosis.py, so a single env setting
    # works whether the consumer reads ``settings`` or imports the
    # constants directly.
    min_posterior: float | None = Field(
        default=None,
        validation_alias=AliasChoices("MIN_POSTERIOR", "BAREUN_MIN_POSTERIOR"),
    )
    max_error_rate: float | None = Field(
        default=None,
        validation_alias=AliasChoices("MAX_ERROR_RATE", "BAREUN_MAX_ERROR_RATE"),
    )

    # ---- GOP method toggle (Track 1, 2026-05-19) ----
    # ``soft`` (default) → ``compute_substitution_gop`` — single-frame estimate at
    # the realized phoneme's emission frame. Cheap; what production has shipped
    # since v1.6.
    # ``forced`` → ``compute_forced_boundary_gop`` — averages the canonical
    # posterior across the CTC forced-alignment span for that canonical phoneme
    # (frames produced by ``bareun_asr.forced_align.ctc_forced_align``, converted
    # to ms via ``frame_rate_hz``). Eliminates soft-boundary contamination on
    # short phonemes (< 40 ms). The 2026-05-19 sweep
    # (``AI/docs/gop-realogit-sweep-2026-05-19.md``) showed L2 ``mean_messages``
    # 2.77 vs 3.03 (more conservative) at identical native rates — i.e. tighter
    # acoustic adherence without raising silence_rate.
    #
    # Default ``soft`` preserves the current production behaviour; flip via env
    # ``GOP_METHOD=forced`` for A/B without redeploying. Forced falls back to
    # soft when ``ctc_forced_align`` returns None (CPU env without torchaudio,
    # vocab mismatch, audio too short) — degraded mode is logged + reflected
    # in the ``gop_method`` metric label.
    gop_method: Literal["soft", "forced"] = Field(
        default="soft", alias="GOP_METHOD"
    )
    # CTC frame rate used for ms↔frame conversion when ``gop_method=forced``.
    # wav2vec2-large with 20 ms stride = 50 Hz; override for other base models.
    gop_frame_rate_hz: float = Field(default=50.0, alias="GOP_FRAME_RATE_HZ")

    # ---- A/B split infrastructure (Track 2, 2026-05-19) ----
    # When ``surface_policy_ab_enabled=true`` the pipeline ignores the static
    # ``surface_policy`` setting for each request and instead picks
    # ``surface_policy_ab_mode_a`` or ``surface_policy_ab_mode_b`` based on a
    # deterministic hash of the request's ``jobId`` (50/50 split). The bucket
    # label is echoed back on the response (``abBucket``), emitted on the
    # ``bareun_worker_utterances_total{ab_bucket}`` metric, and propagated all
    # the way to ``UserPractice.ab_bucket`` so downstream analysis
    # (``BE/speech-worker/scripts/ab_report.py``) can compute bucket-level
    # reward (bookmark/utterance) ratios.
    #
    # Default off (``ab_bucket="off"`` everywhere) so the existing static
    # ``surface_policy`` path is untouched. See
    # ``AI/docs/surface-policy-ab-infra.md`` for the split policy.
    surface_policy_ab_enabled: bool = Field(
        default=False, alias="SURFACE_POLICY_AB_ENABLED"
    )
    surface_policy_ab_mode_a: Literal["l1_only", "l1_plus_process", "all"] = Field(
        default="all", alias="SURFACE_POLICY_AB_MODE_A"
    )
    surface_policy_ab_mode_b: Literal["l1_only", "l1_plus_process", "all"] = Field(
        default="l1_plus_process", alias="SURFACE_POLICY_AB_MODE_B"
    )


@lru_cache
def get_settings() -> Settings:
    return Settings()


settings = get_settings()
