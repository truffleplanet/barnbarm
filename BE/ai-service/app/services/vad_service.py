import io
import wave

import numpy as np
from scipy import signal


def preprocess_audio(audio_bytes: bytes, target_rate: int = 16000) -> bytes:
    """
    음성 전처리 서비스
    """
    with io.BytesIO(audio_bytes) as buf:
        with wave.open(buf, "rb") as wf:
            channels = wf.getnchannels()
            sample_width = wf.getsampwidth()
            framerate = wf.getframerate()
            raw_frames = wf.readframes(wf.getnframes())

    dtype_map = {1: np.int8, 2: np.int16, 4: np.int32}
    dtype = dtype_map.get(sample_width, np.int16)
    audio = np.frombuffer(raw_frames, dtype=dtype).copy()

    if channels > 1:
        audio = audio.reshape(-1, channels).mean(axis=1).astype(dtype)

    if framerate != target_rate:
        n_samples = int(len(audio) * target_rate / framerate)
        audio = signal.resample(audio, n_samples).astype(dtype)
        framerate = target_rate

    frame_size = int(framerate * 0.03)
    rms_values = [
        np.sqrt(np.mean(audio[i : i + frame_size].astype(np.float64) ** 2))
        for i in range(0, len(audio) - frame_size, frame_size)
    ]

    if not rms_values:
        return audio_bytes

    threshold = float(np.percentile(rms_values, 30))
    speech_frames = [
        audio[i * frame_size : (i + 1) * frame_size]
        for i, rms in enumerate(rms_values)
        if rms > threshold
    ]

    if not speech_frames:
        return audio_bytes

    processed = np.concatenate(speech_frames).astype(dtype)

    out_buf = io.BytesIO()
    with wave.open(out_buf, "wb") as wf:
        wf.setnchannels(1)
        wf.setsampwidth(sample_width)
        wf.setframerate(framerate)
        wf.writeframes(processed.tobytes())

    return out_buf.getvalue()
