"""Facebook MMS-TTS backend (HuggingFace `facebook/mms-tts-kor`).

MMS-TTS is a VITS-based multilingual model. The Korean checkpoint accepts
raw Korean text via its own tokenizer; there is no public jamo input
pathway, so this backend declares support only for `raw` and `g2p_pron`
(the latter lets us measure whether feeding g2pK's 발음형 output helps).
"""

from __future__ import annotations

import io
from dataclasses import dataclass

from bareun_common.logging_util import get_logger
from bareun_tts.synth import BackendError, InputMode, TTSBackend

logger = get_logger(__name__)


@dataclass
class MMSConfig:
    model_id: str = "facebook/mms-tts-kor"
    device: str = "auto"  # "cuda" | "cpu" | "auto"
    dtype: str = "float32"  # "float32" | "float16"
    speaking_rate: float = 1.0  # noise_scale / length_scale bias; 1.0 = default


class MMSTTSBackend(TTSBackend):
    name = "mms-tts-kor"
    supported_input_modes = frozenset({"raw", "g2p_pron"})

    def __init__(self, config: MMSConfig | None = None) -> None:
        self.config = config or MMSConfig()
        self._model = None
        self._tokenizer = None
        self._torch = None
        self._sf = None
        self._sample_rate: int = 16000

    @property
    def version(self) -> str:
        try:
            import importlib.metadata as md

            return f"mms-tts-kor:{md.version('transformers')}"
        except Exception as e:
            logger.debug(
                "mms version lookup failed",
                extra={
                    "backend": self.name,
                    "package": "transformers",
                    "error_type": type(e).__name__,
                },
            )
            return "mms-tts-kor:unknown"

    def _resolved_device(self) -> str:
        if self.config.device != "auto":
            return self.config.device
        torch = self._torch
        assert torch is not None
        return "cuda" if torch.cuda.is_available() else "cpu"

    def _ensure_model(self):
        if self._model is not None:
            return
        try:
            import torch
            from transformers import AutoTokenizer, VitsModel
        except ImportError as e:  # pragma: no cover — runtime only
            logger.error(
                "MMS-TTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "transformers",
                    "model_id": self.config.model_id,
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "transformers/torch required for MMS-TTS. Install with: uv sync --extra oss-mms"
            ) from e
        try:
            import soundfile as sf
        except ImportError as e:  # pragma: no cover
            logger.error(
                "MMS-TTS init failed — missing dependency",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "missing_package": "soundfile",
                    "error_type": type(e).__name__,
                },
            )
            raise ImportError(
                "soundfile required to encode MMS output as WAV bytes. "
                "Install with: uv sync --extra oss-mms"
            ) from e

        self._torch = torch
        self._sf = sf
        self._tokenizer = AutoTokenizer.from_pretrained(self.config.model_id)
        model = VitsModel.from_pretrained(self.config.model_id)
        device = self._resolved_device()
        model = model.to(device)
        if self.config.dtype == "float16" and device == "cuda":
            model = model.half()
        model.eval()
        self._model = model
        self._sample_rate = int(getattr(model.config, "sampling_rate", 16000))
        logger.info(
            "MMS-TTS model loaded",
            extra={
                "backend": self.name,
                "model_id": self.config.model_id,
                "device": device,
                "dtype": self.config.dtype,
                "sample_rate": self._sample_rate,
            },
        )

    def synthesize(
        self,
        text: str,
        *,
        input_mode: InputMode,
        voice_id: str | None = None,
    ) -> bytes:
        self._check_mode(input_mode)
        if voice_id:
            # MMS-TTS-kor is a single-speaker checkpoint — no voice selection.
            raise ValueError(f"{self.name}: voice_id not supported; pass None")
        self._ensure_model()
        torch = self._torch
        sf = self._sf
        assert torch is not None and sf is not None and self._tokenizer is not None
        assert self._model is not None

        device = self._resolved_device()
        inputs = self._tokenizer(text, return_tensors="pt").to(device)
        try:
            with torch.no_grad():
                output = self._model(**inputs).waveform
        except Exception as e:
            logger.warning(
                "MMS-TTS synthesis failed",
                exc_info=True,
                extra={
                    "backend": self.name,
                    "text_length": len(text),
                    "error_type": type(e).__name__,
                },
            )
            raise BackendError(f"MMS-TTS synthesis failed: {e}") from e

        waveform = output.squeeze().detach().cpu().float().numpy()
        buf = io.BytesIO()
        sf.write(buf, waveform, self._sample_rate, format="WAV", subtype="PCM_16")
        return buf.getvalue()

    def close(self) -> None:
        self._model = None
        self._tokenizer = None
        # Let PyTorch reclaim GPU memory on next allocation.
        if self._torch is not None and self._torch.cuda.is_available():
            self._torch.cuda.empty_cache()
