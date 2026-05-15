"""Hydra-driven training entrypoint for the ASR module.

Builds on the smoke pipeline (packages/asr/scripts/smoke_train.py) — same
data loader, processor wiring, and CTC loop — but parameterized by the
Hydra config tree:

  - cfg.dataset           manifest paths, source/tier filters, max duration
  - cfg.model             base model, freeze policy
  - cfg.trainer           HF TrainingArguments fields
  - cfg.preprocessing.mode   peak | rms | none

CUDA_VISIBLE_DEVICES must already be set by the caller (scripts/train.py)
before this module is imported — it pulls in torch transitively.
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import numpy as np
import torch
from hydra.core.hydra_config import HydraConfig
from omegaconf import DictConfig, OmegaConf
from torch.utils.data import Dataset as TorchDataset
from transformers import (
    Trainer,
    TrainingArguments,
    Wav2Vec2CTCTokenizer,
    Wav2Vec2FeatureExtractor,
    Wav2Vec2ForCTC,
    Wav2Vec2Processor,
)

from bareun_asr.metrics import (
    EvalRecord,
    ctc_greedy_decode,
    summarize,
)
from bareun_common.audio import load_and_normalize
from bareun_common.logging_util import get_logger

logger = get_logger(__name__)


def _resolve_wav(rec: dict[str, Any], data_root: Path, seoul_prefix: Path) -> Path:
    # Wav-path branching by `source` field — see CLAUDE.md "ASR Dataset".
    if rec["source"] == "seoul":
        return seoul_prefix / rec["wav"]
    return data_root / rec["wav"]


def _load_tier_table(path: Path) -> dict[str, str]:
    if not path.exists():
        logger.warning(
            "tier_table not found — eval strata will be 'unknown'",
            extra={"path": str(path)},
        )
        return {}
    table: dict[str, str] = {}
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if "tier" in r:
                table[r["id"]] = r["tier"]
    return table


def _load_manifest(
    path: Path,
    *,
    sources: list[str] | None,
    tier_filter: list[str] | None,
    tier_table: dict[str, str],
    max_duration: float | None,
    limit: int | None,
    source_weights: dict[str, int] | None = None,
) -> list[dict[str, Any]]:
    """Read + filter a manifest. Train-only callers may pass ``source_weights``
    for Stage 3 ablation (integer replication per source); val/test must
    leave it None so the eval set stays natural.
    """
    src_set = set(sources) if sources else None
    tier_set = set(tier_filter) if tier_filter else None
    out: list[dict[str, Any]] = []
    with path.open() as f:
        for line in f:
            r = json.loads(line)
            if src_set is not None and r["source"] not in src_set:
                continue
            dur = r.get("duration")
            if max_duration is not None and dur is not None and dur > max_duration:
                continue
            if tier_set is not None:
                t = tier_table.get(r["id"], "unknown")
                if t not in tier_set:
                    continue
            out.append(r)
            if limit is not None and len(out) >= limit:
                break
    if source_weights:
        out = _replicate_by_source(out, source_weights)
    return out


def _replicate_by_source(
    records: list[dict[str, Any]], weights: dict[str, int]
) -> list[dict[str, Any]]:
    """Repeat each record `weights[source]` times. Sources not in `weights`
    keep weight 1. Trainer reshuffles every epoch, so duplicates spread out
    naturally; no extra randomization needed here.
    """
    weighted: list[dict[str, Any]] = []
    for r in records:
        n = int(weights.get(r["source"], 1))
        if n <= 0:
            continue
        weighted.extend([r] * n)
    return weighted


class LazyASRDataset(TorchDataset):
    """Lazily decode + normalize wavs at __getitem__ time.

    The records list (~6 MB for 58k entries) is the only constant memory
    cost; decoded audio (~16 GB total at 16 kHz mono float32 across the
    full train split) is held only for the duration of one batch. Files
    are read by DataLoader worker processes in parallel.

    Returns dicts of {audio: ndarray, labels: list[int]}; the
    `CTCDataCollator` handles processor wrapping + padding at batch time.
    """

    def __init__(
        self,
        records: list[dict[str, Any]],
        vocab: dict[str, int],
        *,
        normalize_mode: str,
        sample_rate: int,
        data_root: Path,
        seoul_prefix: Path,
    ) -> None:
        self.records = records
        self.vocab = vocab
        self.normalize_mode = normalize_mode
        self.sample_rate = sample_rate
        self.data_root = data_root
        self.seoul_prefix = seoul_prefix

    def __len__(self) -> int:
        return len(self.records)

    def __getitem__(self, idx: int) -> dict[str, Any]:
        r = self.records[idx]
        wav = _resolve_wav(r, self.data_root, self.seoul_prefix)
        audio = load_and_normalize(
            wav, mode=self.normalize_mode, sample_rate=self.sample_rate
        )
        labels = [self.vocab[p] for p in r["phonemes"].split()]
        return {"audio": audio, "labels": labels}


@dataclass
class CTCDataCollator:
    processor: Wav2Vec2Processor
    sample_rate: int = 16_000
    pad_label_id: int = -100

    def __call__(self, features: list[dict[str, Any]]) -> dict[str, torch.Tensor]:
        # Processor batches audio: per-utt mean/std normalize + pad to max-len.
        audios = [f["audio"] for f in features]
        batch = self.processor(
            audios,
            sampling_rate=self.sample_rate,
            padding=True,
            return_tensors="pt",
        )
        label_features = [{"input_ids": f["labels"]} for f in features]
        labels_batch = self.processor.tokenizer.pad(
            label_features, padding=True, return_tensors="pt"
        )
        labels = labels_batch["input_ids"].masked_fill(
            labels_batch.attention_mask.ne(1), self.pad_label_id
        )
        batch["labels"] = labels
        return batch


def _flatten_metrics(stats: dict[str, Any]) -> dict[str, Any]:
    """Trainer accepts only scalar log entries; flatten nested per_by_*."""
    flat: dict[str, Any] = {"per": stats["per"]}
    for src, val in stats.get("per_by_source", {}).items():
        flat[f"per_{src}"] = val
    for tier, val in stats.get("per_by_tier", {}).items():
        flat[f"per_tier_{tier}"] = val
    for label, val in stats.get("per_by_source_tier", {}).items():
        # 'seoul:clean' → 'per_seoul_clean'
        flat[f"per_{label.replace(':', '_')}"] = val
    for k in ("speaker_per_mean", "speaker_per_p50", "speaker_per_p95"):
        if k in stats:
            flat[k] = stats[k]
    return flat


def _maybe_to_list(value: Any) -> list[Any] | None:
    """OmegaConf ListConfig → plain list; pass through None."""
    if value is None:
        return None
    return list(value)


def _configure_wandb(cfg: DictConfig) -> None:
    """Set WANDB_* env vars from cfg.tracking before Trainer constructs.

    HF Trainer reads these at __init__ when ``report_to`` includes 'wandb'.
    Must run before TrainingArguments — that's the trigger for wandb.init().
    """
    if cfg.trainer.report_to in (None, "none", []):
        return
    if "wandb" not in (
        cfg.trainer.report_to
        if isinstance(cfg.trainer.report_to, str)
        else list(cfg.trainer.report_to)
    ):
        return
    if cfg.tracking.project:
        os.environ.setdefault("WANDB_PROJECT", str(cfg.tracking.project))
    if cfg.tracking.entity:
        os.environ.setdefault("WANDB_ENTITY", str(cfg.tracking.entity))


def train_entrypoint(cfg: DictConfig) -> None:
    print(OmegaConf.to_yaml(cfg))
    _configure_wandb(cfg)
    print(
        f"torch {torch.__version__}  cuda_available={torch.cuda.is_available()}  "
        f"device_count={torch.cuda.device_count()}"
    )
    if torch.cuda.is_available():
        print(f"device 0: {torch.cuda.get_device_name(0)}")

    # module=asr promotes /model, /dataset, /trainer, /preprocessing to
    # root via `# @package _global_` so CLI overrides land directly:
    #   preprocessing=rms   trainer.learning_rate=3e-5   etc.
    ds_cfg = cfg.dataset
    model_cfg = cfg.model
    tr_cfg = cfg.trainer
    pp_cfg = cfg.preprocessing

    data_root = Path(ds_cfg.data_root)
    seoul_prefix = Path(ds_cfg.seoul_prefix)
    vocab_path = Path(ds_cfg.vocab_path)

    with vocab_path.open() as f:
        vocab: dict[str, int] = json.load(f)
    blank_id = vocab["<pad>"]
    id2tok = {i: t for t, i in vocab.items()}
    print(f"vocab: {len(vocab)} entries, blank_id={blank_id}")

    val_tiers = _load_tier_table(Path(ds_cfg.val_stats_path))
    print(f"val tier table: {len(val_tiers)} entries")

    train_sources = _maybe_to_list(ds_cfg.train_sources)
    val_sources = _maybe_to_list(ds_cfg.val_sources)
    val_tier_filter = _maybe_to_list(ds_cfg.val_tiers)
    train_source_weights = (
        dict(ds_cfg.train_source_weights)
        if getattr(ds_cfg, "train_source_weights", None)
        else None
    )

    print(
        f"loading manifests "
        f"(n_train={ds_cfg.n_train}, n_val={ds_cfg.n_val}, "
        f"max_dur={ds_cfg.max_duration_sec}s, "
        f"train_sources={train_sources}, val_sources={val_sources}, "
        f"val_tiers={val_tier_filter}, "
        f"train_source_weights={train_source_weights})"
    )
    train_recs = _load_manifest(
        Path(ds_cfg.manifests.train),
        sources=train_sources,
        tier_filter=None,  # train has no tier table; filter is val-only
        tier_table={},
        max_duration=ds_cfg.max_duration_sec,
        limit=ds_cfg.n_train,
        source_weights=train_source_weights,
    )
    val_recs = _load_manifest(
        Path(ds_cfg.manifests.val),
        sources=val_sources,
        tier_filter=val_tier_filter,
        tier_table=val_tiers,
        max_duration=ds_cfg.max_duration_sec,
        limit=ds_cfg.n_val,
        # never weight val — eval set must stay natural
    )
    print(f"  train={len(train_recs)} val={len(val_recs)}")

    print(f"loading processor + base model: {model_cfg.base}")
    tokenizer = Wav2Vec2CTCTokenizer(
        str(vocab_path),
        unk_token="<unk>",
        pad_token="<pad>",
        word_delimiter_token="|",
    )
    feature_extractor = Wav2Vec2FeatureExtractor.from_pretrained(model_cfg.base)
    processor = Wav2Vec2Processor(feature_extractor=feature_extractor, tokenizer=tokenizer)

    print(f"building lazy datasets (normalize={pp_cfg.mode})")
    ds_kwargs = dict(
        normalize_mode=pp_cfg.mode,
        sample_rate=ds_cfg.sample_rate,
        data_root=data_root,
        seoul_prefix=seoul_prefix,
    )
    train_ds = LazyASRDataset(train_recs, vocab, **ds_kwargs)
    val_ds = LazyASRDataset(val_recs, vocab, **ds_kwargs)

    print(f"instantiating Wav2Vec2ForCTC with new CTC head (vocab={len(vocab)})")
    model_overrides: dict[str, Any] = {
        "vocab_size": len(vocab),
        "ctc_loss_reduction": model_cfg.ctc_loss_reduction,
        "pad_token_id": tokenizer.pad_token_id,
        "ignore_mismatched_sizes": True,
    }
    # SpecAugment knobs — only forward when set so we don't clobber the
    # checkpoint's defaults with None.
    for k in ("mask_time_prob", "mask_time_length",
              "mask_feature_prob", "mask_feature_length"):
        v = getattr(model_cfg, k, None)
        if v is not None:
            model_overrides[k] = v
    model = Wav2Vec2ForCTC.from_pretrained(model_cfg.base, **model_overrides)
    print(
        "  spec_augment: "
        f"time_prob={model.config.mask_time_prob} time_len={model.config.mask_time_length} "
        f"feat_prob={model.config.mask_feature_prob} feat_len={model.config.mask_feature_length}"
    )
    if model_cfg.freeze_feature_encoder:
        model.freeze_feature_encoder()

    def preprocess_logits_for_metrics(logits, labels):
        if isinstance(logits, tuple):
            logits = logits[0]
        return logits.argmax(dim=-1)

    def compute_metrics(eval_pred) -> dict[str, Any]:
        # Trainer eval uses SequentialSampler, so prediction order matches val_recs.
        pred_seqs = ctc_greedy_decode(eval_pred.predictions, blank_id=blank_id)
        label_ids = np.where(
            eval_pred.label_ids == -100, tokenizer.pad_token_id, eval_pred.label_ids
        )
        ref_seqs = [list(seq) for seq in label_ids]
        records = [
            EvalRecord(
                id=r["id"],
                ref_ids=tuple(ref),
                hyp_ids=tuple(hyp),
                source=r["source"],
                speaker=r["speaker"],
                tier=val_tiers.get(r["id"], "unknown"),
            )
            for r, ref, hyp in zip(val_recs, ref_seqs, pred_seqs, strict=True)
        ]
        return _flatten_metrics(summarize(records, id2tok))

    out_dir = Path(tr_cfg.output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    args_kwargs: dict[str, Any] = dict(
        output_dir=str(out_dir),
        per_device_train_batch_size=tr_cfg.per_device_train_batch_size,
        per_device_eval_batch_size=tr_cfg.per_device_eval_batch_size,
        gradient_accumulation_steps=tr_cfg.gradient_accumulation_steps,
        num_train_epochs=tr_cfg.num_train_epochs,
        max_steps=tr_cfg.max_steps,
        learning_rate=tr_cfg.learning_rate,
        warmup_ratio=tr_cfg.warmup_ratio,
        fp16=tr_cfg.fp16,
        logging_steps=tr_cfg.logging_steps,
        eval_strategy=tr_cfg.eval_strategy,
        save_strategy=tr_cfg.save_strategy,
        report_to=tr_cfg.report_to,
        dataloader_num_workers=tr_cfg.dataloader_num_workers,
        remove_unused_columns=False,
        seed=tr_cfg.seed,
    )
    if tr_cfg.eval_steps is not None:
        args_kwargs["eval_steps"] = tr_cfg.eval_steps
    for opt in ("save_total_limit", "metric_for_best_model", "run_name", "lr_scheduler_type"):
        val = tr_cfg.get(opt) if hasattr(tr_cfg, "get") else getattr(tr_cfg, opt, None)
        if val is not None:
            args_kwargs[opt] = val
    if getattr(tr_cfg, "load_best_model_at_end", False):
        args_kwargs["load_best_model_at_end"] = True
    if getattr(tr_cfg, "greater_is_better", None) is not None:
        args_kwargs["greater_is_better"] = tr_cfg.greater_is_better
    args = TrainingArguments(**args_kwargs)

    trainer = Trainer(
        model=model,
        args=args,
        train_dataset=train_ds,
        eval_dataset=val_ds,
        data_collator=CTCDataCollator(processor=processor, sample_rate=ds_cfg.sample_rate),
        compute_metrics=compute_metrics,
        preprocess_logits_for_metrics=preprocess_logits_for_metrics,
        processing_class=processor.feature_extractor,
    )

    print("\n=== eval pre-train ===")
    pre_metrics = trainer.evaluate()
    print(pre_metrics)

    print("\n=== train ===")
    train_result = trainer.train()
    print(train_result.metrics)

    print("\n=== eval post-train ===")
    post_metrics = trainer.evaluate()
    print(post_metrics)

    # Persist metrics to the Hydra run-dir for offline aggregation
    # (asr-results.md is hand-written from these JSON snapshots).
    results = {
        "pre": pre_metrics,
        "train": train_result.metrics,
        "post": post_metrics,
        "config": OmegaConf.to_container(cfg, resolve=True),
    }
    run_dir = Path(HydraConfig.get().runtime.output_dir)
    run_dir.mkdir(parents=True, exist_ok=True)
    results_path = run_dir / "eval_results.json"
    results_path.write_text(json.dumps(results, indent=2, default=str))
    print(f"wrote {results_path}")

    print("\ntrain_entrypoint done.")
