"""vLLM OpenAI server lifecycle.

We boot a single ``vllm serve`` subprocess inside the same container.
Why subprocess and not a sidecar:

- One Pod, one image, one Kafka consumer. Avoids docker-compose-in-Pod
  complexity that RunPod doesn't natively support.
- The Python side calls 127.0.0.1 over OpenAI-compatible HTTP — same
  contract ``bareun_conversation.GemmaTutorClient`` was built for.

Readiness gate: ``await wait_until_ready()`` polls ``/health`` and only
returns once vllm reports a loaded model. The Kafka consumer won't
start before that.
"""

from __future__ import annotations

import asyncio
import logging
import os
import shutil
import signal
import subprocess

import httpx

from app.config.settings import settings

logger = logging.getLogger(__name__)


_proc: subprocess.Popen | None = None


def _binary() -> str:
    # `vllm/vllm-openai` image installs the `vllm` CLI on PATH.
    return shutil.which("vllm") or "/usr/local/bin/vllm"


def _command() -> list[str]:
    # Conversation-worker is text-only — explicitly zero out image/audio
    # multimodal allocations so vLLM doesn't reserve memory for encoders
    # we never call. The Gemma 4 E4B base ships an audio encoder.
    return [
        _binary(),
        "serve",
        settings.gemma_model_dir,
        "--served-model-name", settings.vllm_served_model_name,
        "--host", settings.vllm_server_host,
        "--port", str(settings.vllm_server_port),
        "--max-model-len", str(settings.vllm_max_model_len),
        "--dtype", settings.vllm_dtype,
        "--gpu-memory-utilization", str(settings.vllm_gpu_memory_utilization),
        "--limit-mm-per-prompt", '{"image":0,"audio":0}',
    ]


def start() -> None:
    """Fork vllm. Idempotent — second call is a no-op."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        logger.info("vllm already running (pid=%s)", _proc.pid)
        return

    if not os.path.isdir(settings.gemma_model_dir):
        raise FileNotFoundError(
            f"GEMMA_MODEL_DIR does not exist: {settings.gemma_model_dir}"
        )

    cmd = _command()
    logger.info("Starting vllm: %s", " ".join(cmd))
    _proc = subprocess.Popen(  # noqa: S603 — args are config-derived, not user input
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        # Own process group so SIGTERM during shutdown reaches children too.
        start_new_session=True,
    )
    logger.info("vllm pid=%s", _proc.pid)


def stop() -> None:
    global _proc
    if _proc is None:
        return
    if _proc.poll() is None:
        logger.info("Stopping vllm pid=%s", _proc.pid)
        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            _proc.wait(timeout=30)
        except subprocess.TimeoutExpired:
            os.killpg(os.getpgid(_proc.pid), signal.SIGKILL)
    _proc = None


async def wait_until_ready() -> None:
    """Poll ``/health`` until vllm reports ready or we time out.

    vLLM's OpenAI server exposes ``/health`` returning 200 once the model
    is loaded; before that the request either fails to connect or 503.
    """
    url = f"http://{settings.vllm_server_host}:{settings.vllm_server_port}/health"
    deadline = asyncio.get_event_loop().time() + settings.vllm_startup_timeout_s
    async with httpx.AsyncClient(timeout=2.0) as client:
        while True:
            if _proc is not None and _proc.poll() is not None:
                raise RuntimeError(f"vllm exited early (code={_proc.returncode})")
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    logger.info("vllm ready at %s", url)
                    return
            except httpx.RequestError:
                pass
            if asyncio.get_event_loop().time() >= deadline:
                raise TimeoutError(
                    f"vllm not ready within {settings.vllm_startup_timeout_s}s"
                )
            await asyncio.sleep(1.0)


def is_alive() -> bool:
    return _proc is not None and _proc.poll() is None
