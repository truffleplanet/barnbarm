"""llama.cpp HTTP server lifecycle.

We boot a single ``llama-server`` subprocess inside the same container.
Why subprocess and not a sidecar:

- One Pod, one image, one Kafka consumer. Avoids docker-compose-in-Pod
  complexity that RunPod doesn't natively support.
- The Python side calls 127.0.0.1 over OpenAI-compatible HTTP — same
  contract ``bareun_conversation.GemmaTutorClient`` was built for, so we
  can swap llama.cpp for vLLM later by changing only this module.

Readiness gate: ``await wait_until_ready()`` polls ``/health`` and only
returns once llama-server reports a loaded model. The Kafka consumer
won't start before that.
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
    # The official ggml-org/llama.cpp:server-cuda image installs the
    # server binary on PATH as ``llama-server``.
    return shutil.which("llama-server") or "/app/llama-server"


def _command() -> list[str]:
    return [
        _binary(),
        "--model", settings.gemma_model_path,
        "--alias", settings.llama_model_alias,
        "--host", settings.llama_server_host,
        "--port", str(settings.llama_server_port),
        "--ctx-size", str(settings.llama_ctx_size),
        "--parallel", str(settings.llama_parallel),
        "--n-gpu-layers", str(settings.llama_n_gpu_layers),
        # ``--jinja`` lets the server apply Gemma's chat template to the
        # OpenAI ``messages`` array we send. Without it the server may
        # concatenate raw role markers and confuse the model.
        "--jinja",
    ]


def start() -> None:
    """Fork llama-server. Idempotent — second call is a no-op."""
    global _proc
    if _proc is not None and _proc.poll() is None:
        logger.info("llama-server already running (pid=%s)", _proc.pid)
        return

    if not os.path.exists(settings.gemma_model_path):
        raise FileNotFoundError(
            f"GEMMA_MODEL_PATH does not exist: {settings.gemma_model_path}"
        )

    cmd = _command()
    logger.info("Starting llama-server: %s", " ".join(cmd))
    _proc = subprocess.Popen(  # noqa: S603 — args are config-derived, not user input
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.STDOUT,
        # Own process group so SIGTERM during shutdown reaches children too.
        start_new_session=True,
    )
    logger.info("llama-server pid=%s", _proc.pid)


def stop() -> None:
    global _proc
    if _proc is None:
        return
    if _proc.poll() is None:
        logger.info("Stopping llama-server pid=%s", _proc.pid)
        try:
            os.killpg(os.getpgid(_proc.pid), signal.SIGTERM)
        except ProcessLookupError:
            pass
        try:
            _proc.wait(timeout=10)
        except subprocess.TimeoutExpired:
            os.killpg(os.getpgid(_proc.pid), signal.SIGKILL)
    _proc = None


async def wait_until_ready() -> None:
    """Poll ``/health`` until llama-server reports ready or we time out.

    llama.cpp's server exposes ``/health`` returning ``{"status":"ok"}``
    once the model is loaded. Before that it returns 503.
    """
    url = f"http://{settings.llama_server_host}:{settings.llama_server_port}/health"
    deadline = asyncio.get_event_loop().time() + settings.llama_startup_timeout_s
    async with httpx.AsyncClient(timeout=2.0) as client:
        while True:
            if _proc is not None and _proc.poll() is not None:
                raise RuntimeError(
                    f"llama-server exited early (code={_proc.returncode})"
                )
            try:
                resp = await client.get(url)
                if resp.status_code == 200:
                    logger.info("llama-server ready at %s", url)
                    return
            except httpx.RequestError:
                pass
            if asyncio.get_event_loop().time() >= deadline:
                raise TimeoutError(
                    f"llama-server not ready within {settings.llama_startup_timeout_s}s"
                )
            await asyncio.sleep(1.0)


def is_alive() -> bool:
    return _proc is not None and _proc.poll() is None
