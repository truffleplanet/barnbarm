#!/usr/bin/env python3
"""
ASR 체크포인트 HuggingFace 업로드 스크립트 (재사용 가능)

사용법:
    cd AI
    uv run python scripts/upload_asr_checkpoint_to_hf.py \
        --checkpoint /path/to/checkpoint-NNNNN \
        --vocab /path/to/vocab.json \
        --repo-id seunghun9927/bareun-wav2vec2-korean-phoneme-v1 \
        [--public]  # default: private

환경변수:
    HF_TOKEN: HuggingFace API 토큰 (없으면 ~/.cache/huggingface/token 사용)
"""

import argparse
import os
import shutil
import sys
import tempfile
import time
from pathlib import Path


def build_tokenizer_files(staging_dir: Path) -> None:
    """Wav2Vec2CTCTokenizer에 필요한 tokenizer 설정 파일 생성."""
    import json

    tokenizer_config = {
        "bos_token": "<s>",
        "cls_token": "<s>",
        "do_lower_case": False,
        "eos_token": "</s>",
        "mask_token": "<mask>",
        "model_max_length": 1024,
        "pad_token": "<pad>",
        "sep_token": "</s>",
        "tokenizer_class": "Wav2Vec2CTCTokenizer",
        "unk_token": "<unk>",
        "word_delimiter_token": "|",
    }
    special_tokens_map = {
        "bos_token": "<s>",
        "eos_token": "</s>",
        "pad_token": "<pad>",
        "unk_token": "<unk>",
    }

    (staging_dir / "tokenizer_config.json").write_text(
        json.dumps(tokenizer_config, indent=2, ensure_ascii=False)
    )
    (staging_dir / "special_tokens_map.json").write_text(
        json.dumps(special_tokens_map, indent=2, ensure_ascii=False)
    )


def upload_checkpoint(
    checkpoint_dir: Path,
    vocab_path: Path,
    repo_id: str,
    private: bool = True,
    commit_message: str | None = None,
) -> str:
    """
    체크포인트를 HuggingFace Hub에 업로드한다.

    Parameters
    ----------
    checkpoint_dir : 학습된 체크포인트 디렉토리 (model.safetensors, config.json 등)
    vocab_path     : K-SAMPA vocab.json 경로
    repo_id        : HF repo ID (e.g. "username/model-name")
    private        : True이면 private repo (권장 — AIHub 라이선스 안전)
    commit_message : HF commit message

    Returns
    -------
    HF repo URL
    """
    from huggingface_hub import HfApi

    api = HfApi()

    # 스테이징 디렉토리 준비
    with tempfile.TemporaryDirectory(prefix="hf_upload_") as tmpdir:
        staging = Path(tmpdir)

        # 업로드할 파일 복사 (학습 전용 파일 제외)
        upload_files = [
            "config.json",
            "model.safetensors",
            "preprocessor_config.json",
        ]
        # pytorch_model.bin도 있으면 복사 (safetensors 없을 때 폴백)
        if (checkpoint_dir / "pytorch_model.bin").exists():
            upload_files.append("pytorch_model.bin")

        for fname in upload_files:
            src = checkpoint_dir / fname
            if src.exists():
                shutil.copy2(src, staging / fname)
                print(f"  copied: {fname} ({src.stat().st_size / 1e6:.1f} MB)")
            else:
                print(f"  skip (not found): {fname}", file=sys.stderr)

        # vocab.json 복사
        shutil.copy2(vocab_path, staging / "vocab.json")
        print(f"  copied: vocab.json")

        # tokenizer 설정 파일 생성
        build_tokenizer_files(staging)
        print("  generated: tokenizer_config.json, special_tokens_map.json")

        # README.md가 있으면 복사
        readme = checkpoint_dir / "README.md"
        if readme.exists():
            shutil.copy2(readme, staging / "README.md")
            print("  copied: README.md")

        # repo 생성 (exist_ok=True)
        api.create_repo(
            repo_id=repo_id,
            repo_type="model",
            private=private,
            exist_ok=True,
        )
        print(f"\nRepo created/exists: https://huggingface.co/{repo_id} (private={private})")

        # 업로드
        if commit_message is None:
            commit_message = f"Add checkpoint: {checkpoint_dir.name}"

        print(f"\nUploading to {repo_id}...")
        t0 = time.time()
        api.upload_folder(
            folder_path=str(staging),
            repo_id=repo_id,
            repo_type="model",
            commit_message=commit_message,
            # 학습 전용 파일은 ignore (혹시 실수로 복사된 경우 대비)
            ignore_patterns=["*.pt", "*.pth", "rng_state*", "optimizer*",
                             "scaler*", "scheduler*", "trainer_state*", "training_args*"],
        )
        elapsed = time.time() - t0
        url = f"https://huggingface.co/{repo_id}"
        print(f"Upload complete in {elapsed:.1f}s → {url}")
        return url


def main():
    parser = argparse.ArgumentParser(description="Upload ASR checkpoint to HuggingFace Hub")
    parser.add_argument(
        "--checkpoint",
        type=Path,
        default=Path(
            "/home/j-k14a302/S14P31A302/.claude/worktrees/track-g-asr-train"
            "/AI/outputs/2026-05-19/11-28-18/checkpoints/checkpoint-75495"
        ),
        help="Path to the checkpoint directory",
    )
    parser.add_argument(
        "--vocab",
        type=Path,
        default=Path(
            "/home/j-k14a302/S14P31A302/.claude/worktrees/track-g-asr-train"
            "/AI/data/dataset_build/artifacts/combined/vocab.json"
        ),
        help="Path to vocab.json",
    )
    parser.add_argument(
        "--repo-id",
        default="seunghun9927/bareun-wav2vec2-korean-phoneme-v1",
        help="HuggingFace repo ID",
    )
    parser.add_argument(
        "--public",
        action="store_true",
        default=False,
        help="Make repo public (default: private — recommended for AIHub license safety)",
    )
    parser.add_argument(
        "--commit-message",
        default="Add checkpoint-75495: val PER 4.24%, Stage 3 winner (V100 32GB, 7h41m)",
        help="HF commit message",
    )

    args = parser.parse_args()

    if not args.checkpoint.exists():
        print(f"ERROR: checkpoint not found: {args.checkpoint}", file=sys.stderr)
        sys.exit(1)
    if not args.vocab.exists():
        print(f"ERROR: vocab not found: {args.vocab}", file=sys.stderr)
        sys.exit(1)

    print(f"Checkpoint : {args.checkpoint}")
    print(f"Vocab      : {args.vocab}")
    print(f"Repo       : {args.repo_id} (private={not args.public})")
    print()

    url = upload_checkpoint(
        checkpoint_dir=args.checkpoint,
        vocab_path=args.vocab,
        repo_id=args.repo_id,
        private=not args.public,
        commit_message=args.commit_message,
    )
    print(f"\nDone: {url}")


if __name__ == "__main__":
    main()
