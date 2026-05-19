"""Whisper 모델 로드 + 추론 — transformers 기반.

stack: ``transformers.WhisperForConditionalGeneration`` + 표준
``transformers.WhisperProcessor``. faster-whisper(ctranslate2) 가 RTF
는 빠르지만 ctranslate2 가 자체 weight 포맷 (커스텀 변환 필요) 이라
한국어 fine-tune checkpoint 가 매번 추가 변환 과정을 거쳐야 한다.
"기본 whisper" 요구는 PyTorch + transformers stack 으로 해석.

GPU 미가용 환경 (단위 테스트 / 로컬 smoke) 에서도 동작하도록 device
auto-detect + cpu 폴백. 잘못된 cuda 명시는 hard fail (silent fallback
이 latency 10x 차이를 가려 사고로 이어지는 것을 차단 — 트랙 J1 의 약속).
"""

from __future__ import annotations

import asyncio
import functools
import io
import logging
import time
from dataclasses import dataclass
from typing import Any

from app.config.settings import settings

logger = logging.getLogger(__name__)


# ---- module-level singleton ----
# whisper-large-v3-turbo 는 fp16 1.5GB. 모델을 매 요청 다시 만들면 OOM /
# latency 모두 폭발. 단일 인스턴스에 asyncio 락으로 직렬화 + cold-load.
_model = None
_processor = None
_device: str | None = None
_dtype: Any = None
_load_lock = asyncio.Lock()


@dataclass(frozen=True)
class TranscriptionResult:
    """1-pass transcribe 결과.

    OpenAI Whisper 의 표준 출력 (text / language / segments / duration)
    스키마와 호환되도록 정렬.
    """

    text: str
    language: str
    duration_seconds: float
    # transformers 의 ``generate`` 는 segment timestamps 도 반환 가능
    # (return_timestamps=True). 회화 분석엔 거의 안 쓰지만 batch HTTP
    # caller 가 원할 수 있어 노출.
    segments: list[dict] | None = None
    model_id: str = ""


def _cuda_available() -> bool:
    try:
        import torch  # type: ignore[import]

        return bool(torch.cuda.is_available())
    except Exception:
        return False


def _resolve_device(spec: str) -> str:
    """``auto`` → cuda 가용 시 cuda, 아니면 cpu. ``cuda*`` 명시는 hard fail."""
    if spec == "auto":
        return "cuda" if _cuda_available() else "cpu"
    if spec.startswith("cuda"):
        if not _cuda_available():
            raise ValueError(
                f"WHISPER_DEVICE={spec!r} requested but CUDA is not available. "
                "Set WHISPER_DEVICE=cpu for CPU mode, or fix CUDA. Refusing to "
                "silently fall back — production latency depends on GPU."
            )
        return spec
    if spec == "cpu":
        return "cpu"
    raise ValueError(f"Unknown WHISPER_DEVICE={spec!r}")


def _resolve_dtype(spec: str, device: str):
    """Torch dtype 결정. auto + cuda → fp16. auto + cpu → fp32."""
    import torch  # type: ignore[import]

    if spec == "auto":
        return torch.float16 if device.startswith("cuda") else torch.float32
    return {
        "fp16": torch.float16,
        "fp32": torch.float32,
        "bf16": torch.bfloat16,
    }[spec]


def _load_blocking(model_id: str, device: str, dtype, hf_token: str | None):
    """transformers 의 from_pretrained 는 blocking + 수십 초 단위 — executor 에서 실행."""
    from transformers import (  # type: ignore[import]
        WhisperForConditionalGeneration,
        WhisperProcessor,
    )

    kwargs: dict[str, Any] = {"torch_dtype": dtype}
    if hf_token:
        kwargs["token"] = hf_token

    processor = WhisperProcessor.from_pretrained(model_id, token=hf_token)
    model = WhisperForConditionalGeneration.from_pretrained(model_id, **kwargs)
    model.to(device)
    model.eval()
    return model, processor


async def get_model():
    """Return (model, processor, device, dtype) — loading once."""
    global _model, _processor, _device, _dtype
    if _model is not None:
        return _model, _processor, _device, _dtype

    async with _load_lock:
        if _model is not None:
            return _model, _processor, _device, _dtype

        device = _resolve_device(settings.whisper_device)
        dtype = _resolve_dtype(settings.whisper_dtype, device)
        logger.info(
            "whisper.load.start model=%s device=%s dtype=%s",
            settings.whisper_model_id, device, dtype,
        )
        loop = asyncio.get_running_loop()
        t0 = time.perf_counter()
        model, processor = await loop.run_in_executor(
            None,
            functools.partial(
                _load_blocking,
                settings.whisper_model_id,
                device,
                dtype,
                settings.hf_token,
            ),
        )
        elapsed = time.perf_counter() - t0
        _model, _processor, _device, _dtype = model, processor, device, dtype
        logger.info(
            "whisper.load.done elapsed_seconds=%.2f model=%s device=%s",
            elapsed, settings.whisper_model_id, device,
        )
        return _model, _processor, _device, _dtype


def _decode_audio_to_pcm16k(audio_bytes: bytes, target_sr: int) -> "Any":
    """디코드 + (필요 시) resample → numpy float32 mono.

    ai-service 가 이미 16k mono WAV 로 보내므로 fast-path 는 그대로 통과.
    안전망으로 sample rate 검사 + 다운/업샘플.
    """
    import numpy as np  # type: ignore[import]
    import soundfile as sf  # type: ignore[import]

    with io.BytesIO(audio_bytes) as buf:
        data, sr = sf.read(buf, dtype="float32", always_2d=False)

    # 다채널 → mono
    if data.ndim == 2:
        data = data.mean(axis=1)

    if sr != target_sr:
        import torch  # type: ignore[import]
        import torchaudio  # type: ignore[import]

        tensor = torch.from_numpy(data).unsqueeze(0)
        resampled = torchaudio.functional.resample(tensor, sr, target_sr)
        data = resampled.squeeze(0).numpy()

    return data.astype(np.float32)


def _transcribe_blocking(
    audio_array,
    *,
    language: str,
    task: str,
    beam_size: int,
    max_new_tokens: int,
    return_segments: bool,
) -> TranscriptionResult:
    """단일 utterance 추론. 동기 함수 — caller 가 executor 로 디스패치."""
    import numpy as np  # type: ignore[import]
    import torch  # type: ignore[import]

    model, processor, device, dtype = _model, _processor, _device, _dtype
    if model is None or processor is None:
        raise RuntimeError("Whisper model not loaded yet (call get_model first).")

    sr = settings.target_sample_rate
    duration_seconds = float(len(audio_array)) / float(sr)

    inputs = processor(
        audio_array,
        sampling_rate=sr,
        return_tensors="pt",
    )
    input_features = inputs.input_features.to(device=device, dtype=dtype)

    # transformers 는 (forced_)decoder_ids 로 언어/태스크 지정.
    forced_decoder_ids = processor.get_decoder_prompt_ids(
        language=language, task=task
    )

    gen_kwargs: dict[str, Any] = {
        "forced_decoder_ids": forced_decoder_ids,
        "max_new_tokens": max_new_tokens,
        "num_beams": max(1, int(beam_size)),
    }
    if return_segments:
        gen_kwargs["return_timestamps"] = True

    with torch.inference_mode():
        generated_ids = model.generate(input_features, **gen_kwargs)

    text = processor.batch_decode(generated_ids, skip_special_tokens=True)[0].strip()

    segments = None
    if return_segments:
        # decode + timestamps → 간단한 segment list 로 변환.
        decoded = processor.batch_decode(
            generated_ids,
            skip_special_tokens=False,
            decode_with_timestamps=True,
        )[0]
        segments = _parse_segments_with_timestamps(decoded)

    return TranscriptionResult(
        text=text,
        language=language,
        duration_seconds=duration_seconds,
        segments=segments,
        model_id=settings.whisper_model_id,
    )


def _parse_segments_with_timestamps(decoded: str) -> list[dict]:
    """``<|0.00|>안녕<|2.50|>`` 형식을 segment 리스트로."""
    import re

    pattern = re.compile(r"<\|(\d+\.\d+)\|>([^<]*)")
    out: list[dict] = []
    last_ts: float | None = None
    last_text: str | None = None
    for ts_str, text in pattern.findall(decoded):
        ts = float(ts_str)
        if last_ts is not None:
            stripped = (last_text or "").strip()
            if stripped:
                out.append({"start": last_ts, "end": ts, "text": stripped})
        last_ts = ts
        last_text = text
    return out


async def transcribe_bytes(
    audio_bytes: bytes,
    *,
    language: str | None = None,
    beam_size: int | None = None,
    return_segments: bool = False,
) -> TranscriptionResult:
    """HTTP transcribe endpoint 의 핵심.

    audio_bytes → decode → mel → generate → decode → TranscriptionResult.
    """
    await get_model()

    audio_array = _decode_audio_to_pcm16k(audio_bytes, settings.target_sample_rate)
    if audio_array.size == 0:
        raise ValueError("empty audio")

    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        functools.partial(
            _transcribe_blocking,
            audio_array,
            language=language or settings.whisper_language,
            task=settings.whisper_task,
            beam_size=beam_size or settings.whisper_beam_size,
            max_new_tokens=settings.whisper_max_new_tokens,
            return_segments=return_segments,
        ),
    )


async def transcribe_array(
    audio_array,
    *,
    language: str | None = None,
    beam_size: int | None = None,
    return_segments: bool = False,
) -> TranscriptionResult:
    """이미 디코드된 numpy float32 mono @16k 입력. WS 스트리밍에서 사용."""
    await get_model()
    loop = asyncio.get_running_loop()
    return await loop.run_in_executor(
        None,
        functools.partial(
            _transcribe_blocking,
            audio_array,
            language=language or settings.whisper_language,
            task=settings.whisper_task,
            beam_size=beam_size or settings.whisper_beam_size,
            max_new_tokens=settings.whisper_max_new_tokens,
            return_segments=return_segments,
        ),
    )


def is_loaded() -> bool:
    return _model is not None
