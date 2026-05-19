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
import json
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


def _chat_template_jinja_path(model_dir: str) -> str | None:
    """``chat_template.jinja`` 파일 경로 (있으면) — Gemma 4 처럼 멀티모달
    변종은 chat_template 을 tokenizer_config.json 이 아닌 별도 .jinja 파일로
    분리해 둔다. vLLM 의 ``--chat-template`` 인자에 그대로 전달.
    """
    path = os.path.join(model_dir, "chat_template.jinja")
    return path if os.path.isfile(path) else None


def _has_chat_template(model_dir: str) -> bool:
    """chat_template 이 어느 한 source 라도 있는지 확인.

    transformers v4.44+ 부터 default chat template 폴백이 제거됐기 때문에,
    chat_template 없는 스냅샷을 vLLM 으로 띄우면 OpenAI
    ``/v1/chat/completions`` 가 "default chat template is no longer allowed"
    400 으로 모든 요청을 거절한다. Pod 부팅 시점에 명시적 에러로 끊어
    운영 트래픽이 들어오기 전에 잡는다.

    Source 우선순위 (어느 하나라도 있으면 OK):

    1. ``tokenizer_config.json`` 의 ``chat_template`` 키 (Gemma 2/3, Llama
       3.x 등 텍스트 전용 instruct 모델의 표준 형식).
    2. ``chat_template.jinja`` 별도 파일 — **Gemma 4 E4B-it 등 멀티모달**
       instruct 변종은 이 형식만 들고 있고 tokenizer_config.json 에는
       필드가 비어 있다. vLLM 은 ``--chat-template <path>`` 인자로 받아
       tokenizer 에 attach. 본 함수는 존재 여부만 본다 — wiring 은
       ``_command()`` 가 처리.
    3. ``processor_config.json`` 의 ``chat_template`` 필드 (멀티모달
       processor 패턴의 일부 모델).

    ``tokenizer_config.json`` 자체가 없는 (pre-tokenizer 디렉토리 / Q&A
    only 변종) 케이스는 보수적으로 ``True`` 를 돌려 (확인 불가) 시작을
    막지 않는다. 그 외엔 셋 다 없으면 False — 명시적으로 거절.
    """
    cfg_path = os.path.join(model_dir, "tokenizer_config.json")
    proc_path = os.path.join(model_dir, "processor_config.json")
    jinja_path = os.path.join(model_dir, "chat_template.jinja")

    # 디렉토리 자체가 비정상이면 보수적 통과 (다른 가드가 잡는다)
    if not os.path.isfile(cfg_path):
        logger.warning(
            "tokenizer_config.json not found under %s — skipping chat-template check",
            model_dir,
        )
        return True

    # 1) tokenizer_config.json 필드
    try:
        with open(cfg_path, encoding="utf-8") as fp:
            cfg = json.load(fp)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("failed to read %s (%s) — skipping chat-template check", cfg_path, exc)
        return True
    tmpl = cfg.get("chat_template")
    if isinstance(tmpl, list):
        if len(tmpl) > 0:
            return True
    elif tmpl:
        return True

    # 2) chat_template.jinja 파일 (Gemma 4 패턴)
    if os.path.isfile(jinja_path):
        logger.info(
            "chat_template.jinja detected at %s — will pass to vLLM via --chat-template",
            jinja_path,
        )
        return True

    # 3) processor_config.json 필드 (멀티모달 processor)
    if os.path.isfile(proc_path):
        try:
            with open(proc_path, encoding="utf-8") as fp:
                proc_cfg = json.load(fp)
            if proc_cfg.get("chat_template"):
                return True
        except (OSError, json.JSONDecodeError):
            pass

    return False


def _command() -> list[str]:
    # Conversation-worker is text-only — explicitly zero out image/audio
    # multimodal allocations so vLLM doesn't reserve memory for encoders
    # we never call. The Gemma 4 E4B base ships an audio encoder.
    cmd = [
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
    # Gemma 4 E4B-it 등은 chat_template 을 별도 .jinja 파일로 분리해서
    # 둔다 (tokenizer_config.json 의 chat_template 필드는 비어 있음).
    # vLLM 0.20+ 의 ``--chat-template <path>`` 인자에 직접 전달해야
    # tokenizer 에 attach 되고 /v1/chat/completions 가 200 으로 응답.
    # 텍스트 전용 instruct (Gemma 2/3, Llama 3 등) 는 이 파일이 없고
    # tokenizer_config.json 의 필드에 inline 으로 들어있어 인자 불필요.
    jinja = _chat_template_jinja_path(settings.gemma_model_dir)
    if jinja:
        cmd.extend(["--chat-template", jinja])
    return cmd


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

    # Fail-fast: chat_template 이 어디에도 없으면 OpenAI chat completions
    # 가 400 으로 거절된다. Pod 부팅 단계에서 명시적 에러로 끊어 운영
    # 트래픽이 들어오기 전에 잡는다.
    if not _has_chat_template(settings.gemma_model_dir):
        raise RuntimeError(
            "Gemma snapshot at "
            f"{settings.gemma_model_dir} has no chat_template — vLLM chat "
            "completions will 400 on every request. Confirmed sources checked: "
            "tokenizer_config.json[chat_template], chat_template.jinja, "
            "processor_config.json[chat_template]. Rebuild the image with an "
            "instruct variant (e.g. google/gemma-4-E4B-it; Gemma 4 ships the "
            "template in chat_template.jinja which the build pulls automatically)."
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
