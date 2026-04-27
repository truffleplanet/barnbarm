"""Hydra entry point for one TTS evaluation run.

Usage:
    uv run python scripts/run_tts_experiment.py \\
        module=tts dataset=tts_eval \\
        experiment=tts_eval_pilot \\
        backend=google input_mode=raw

Specify `input_mode` ∈ {raw, g2p_pron, jamo} and a backend config under
`configs/backend/`. Re-running with the same args resumes (skips case_ids
already written to the JSONL under `reports/tts_eval_runs/`).
"""

from __future__ import annotations

import hydra
from bareun_tts.eval.whisper_scorer import WhisperConfig, WhisperScorer
from bareun_tts.runner import RunConfig, run
from omegaconf import DictConfig, OmegaConf


@hydra.main(version_base=None, config_path="../configs", config_name="config")
def main(cfg: DictConfig) -> None:
    print(OmegaConf.to_yaml(cfg))
    if cfg.get("module", {}).get("name") != "tts":
        raise SystemExit("run_tts_experiment.py expects module=tts")

    dataset = cfg.get("dataset")
    if dataset is None:
        raise SystemExit("Set dataset=tts_eval (required)")
    suite_path = dataset.suite_path

    input_mode = cfg.get("input_mode")
    if input_mode not in ("raw", "g2p_pron", "jamo"):
        raise SystemExit("Set input_mode ∈ {raw, g2p_pron, jamo}")

    backend = hydra.utils.instantiate(cfg.backend)
    whisper_cfg = cfg.get("whisper")
    scorer = WhisperScorer(
        WhisperConfig(**OmegaConf.to_container(whisper_cfg, resolve=True))  # type: ignore[arg-type]
        if whisper_cfg is not None
        else None
    )

    run_cfg = RunConfig(
        backend=backend,
        input_mode=input_mode,
        suite_path=suite_path,
        priority_filter=cfg.get("priority_filter"),
        output_root=cfg.get("output_root", "outputs/tts_eval"),
        reports_root=cfg.get("reports_root", "reports/tts_eval_runs"),
        cer_threshold=float(cfg.get("cer_threshold", 0.10)),
        voice_id=cfg.get("voice_id"),
        seed=cfg.get("seed"),
        whisper=scorer,
    )
    jsonl_path = run(run_cfg)
    print(f"[OK] records written to {jsonl_path}")


if __name__ == "__main__":
    main()
