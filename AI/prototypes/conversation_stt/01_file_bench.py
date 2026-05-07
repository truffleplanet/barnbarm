# /// script
# requires-python = ">=3.11,<3.12"
# dependencies = [
#   "faster-whisper>=1.0",
#   "soundfile>=0.12",
#   "numpy>=1.26",
# ]
# ///
"""
File-input latency / quality bench for Korean STT.

Usage:
  CUDA_VISIBLE_DEVICES=3 uv run AI/prototypes/conversation_stt/01_file_bench.py \\
      --files AI/data/zeroth_korean/test_data_01/003/104/104_003_1313.flac

Defaults to deepdml/faster-whisper-large-v3-turbo-ct2 (CT2 conversion of OpenAI
official whisper-large-v3-turbo). First run downloads the checkpoint (~1.5GB)
into the HF cache. Set --model Systran/faster-whisper-large-v3 for full v3.
"""

from __future__ import annotations

import argparse
import time
from pathlib import Path

import soundfile as sf
from faster_whisper import WhisperModel

DEFAULT_MODEL = "deepdml/faster-whisper-large-v3-turbo-ct2"
DEFAULT_SAMPLE = "AI/data/zeroth_korean/test_data_01/003/104/104_003_1313.flac"


def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--model", default=DEFAULT_MODEL, help=f"HF model id (default: {DEFAULT_MODEL})")
    p.add_argument("--device", default="cuda", choices=["cuda", "cpu"])
    p.add_argument("--compute-type", default="float16", help="float16 | int8_float16 | int8 | float32")
    p.add_argument("--files", nargs="*", default=[DEFAULT_SAMPLE], help="Audio files to transcribe")
    p.add_argument("--repeat", type=int, default=2, help="Re-transcribe each file N times to separate cold from warm")
    p.add_argument("--beam-size", type=int, default=1)
    return p.parse_args()


def load_model(model_id: str, device: str, compute_type: str) -> WhisperModel:
    print(f"[load] {model_id}  device={device}  compute_type={compute_type}")
    t0 = time.perf_counter()
    m = WhisperModel(model_id, device=device, compute_type=compute_type)
    print(f"[load] ready in {time.perf_counter() - t0:.2f}s\n")
    return m


def transcribe_one(model: WhisperModel, path: Path, beam_size: int) -> tuple[str, float, float]:
    info = sf.info(str(path))
    duration_s = info.frames / info.samplerate

    t0 = time.perf_counter()
    segments, _ = model.transcribe(
        str(path),
        language="ko",
        beam_size=beam_size,
        condition_on_previous_text=False,
        vad_filter=False,
        temperature=(0.0, 0.2, 0.4, 0.6, 0.8, 1.0),
        compression_ratio_threshold=2.4,
        log_prob_threshold=-1.0,
        no_speech_threshold=0.6,
    )
    text = "".join(seg.text for seg in segments).strip()
    elapsed = time.perf_counter() - t0
    return text, elapsed, duration_s


def main() -> None:
    args = parse_args()
    model = load_model(args.model, args.device, args.compute_type)

    print(f"{'file':45s}  {'pass':>4s}  {'audio_s':>8s}  {'infer_s':>8s}  {'RTF':>6s}  text")
    print("-" * 120)

    for fpath in args.files:
        path = Path(fpath)
        if not path.exists():
            print(f"[skip] {path}  (not found)")
            continue
        for i in range(args.repeat):
            text, infer_s, dur_s = transcribe_one(model, path, args.beam_size)
            rtf = infer_s / dur_s if dur_s else float("inf")
            tag = "cold" if i == 0 else f"warm{i}"
            short = path.name
            print(f"{short:45s}  {tag:>4s}  {dur_s:>8.2f}  {infer_s:>8.3f}  {rtf:>6.3f}  {text}")
        print()


if __name__ == "__main__":
    main()
