"""Regression guard for the chat_template hotfix.

transformers v4.44+ removed the implicit default chat template fallback. If
the conversation-worker image is built against the **base** Gemma 4 E4B
(``google/gemma-4-E4B``) whose tokenizer ships no ``chat_template``, the
first ``/v1/chat/completions`` request 400s with::

    "default chat template is no longer allowed, so you must provide a chat
    template if the tokenizer does not define one."

The Jenkinsfile default now pins to the instruct (``-it``) variant, but
``vllm_server.start()`` also checks ``tokenizer_config.json`` at boot so
we fail fast at Pod startup instead of leaking 400s into production.
"""

from __future__ import annotations

import json
import pathlib

import pytest

from app.core import vllm_server


def _write_cfg(tmp_path: pathlib.Path, payload: dict) -> pathlib.Path:
    cfg = tmp_path / "tokenizer_config.json"
    cfg.write_text(json.dumps(payload), encoding="utf-8")
    return tmp_path


def test_has_chat_template_true_when_template_present(tmp_path: pathlib.Path) -> None:
    _write_cfg(tmp_path, {"chat_template": "{% for m in messages %}{{ m }}{% endfor %}"})
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_has_chat_template_false_when_template_missing(tmp_path: pathlib.Path) -> None:
    _write_cfg(tmp_path, {"model_max_length": 8192})
    assert vllm_server._has_chat_template(str(tmp_path)) is False


def test_has_chat_template_false_when_template_empty_string(tmp_path: pathlib.Path) -> None:
    _write_cfg(tmp_path, {"chat_template": ""})
    assert vllm_server._has_chat_template(str(tmp_path)) is False


def test_has_chat_template_true_when_template_is_list_of_named(tmp_path: pathlib.Path) -> None:
    # Some HF repos ship multiple named templates (default + tool-use).
    _write_cfg(
        tmp_path,
        {"chat_template": [{"name": "default", "template": "{{ messages }}"}]},
    )
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_has_chat_template_permissive_when_config_missing(tmp_path: pathlib.Path) -> None:
    # No tokenizer_config.json at all → don't block (could be a pre-tokenizer
    # directory or a variant we don't recognise). Boot proceeds.
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_has_chat_template_permissive_when_config_unreadable(tmp_path: pathlib.Path) -> None:
    (tmp_path / "tokenizer_config.json").write_text("{not-json", encoding="utf-8")
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_start_raises_when_chat_template_missing(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    _write_cfg(tmp_path, {"model_max_length": 8192})
    monkeypatch.setattr(vllm_server.settings, "gemma_model_dir", str(tmp_path))
    # Make sure no stale process state confuses the guard.
    monkeypatch.setattr(vllm_server, "_proc", None)

    with pytest.raises(RuntimeError, match="chat_template"):
        vllm_server.start()


# ─────────────────────────────────────────────────────────────────────────────
# Gemma 4 멀티모달 instruct 변종 — chat_template 이 별도 .jinja 파일로 분리.
# tokenizer_config.json 의 chat_template 필드는 비어 있어도 jinja 파일이 있으면
# vLLM 이 --chat-template 인자로 받아서 정상 동작.
# ─────────────────────────────────────────────────────────────────────────────


def test_has_chat_template_true_when_jinja_file_present(tmp_path: pathlib.Path) -> None:
    """Gemma 4 패턴 — tokenizer_config 에는 필드 없지만 .jinja 분리."""
    _write_cfg(tmp_path, {"model_max_length": 8192})  # field 부재
    (tmp_path / "chat_template.jinja").write_text(
        "{% for m in messages %}{{ m.content }}{% endfor %}",
        encoding="utf-8",
    )
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_has_chat_template_true_when_processor_config_has_field(tmp_path: pathlib.Path) -> None:
    """멀티모달 processor 패턴 — processor_config.json 의 chat_template 필드."""
    _write_cfg(tmp_path, {"model_max_length": 8192})  # tokenizer 측 부재
    (tmp_path / "processor_config.json").write_text(
        json.dumps({"chat_template": "{{ messages }}"}),
        encoding="utf-8",
    )
    assert vllm_server._has_chat_template(str(tmp_path)) is True


def test_has_chat_template_false_when_all_three_sources_empty(tmp_path: pathlib.Path) -> None:
    """tokenizer_config / .jinja / processor_config 모두 비어있으면 거절."""
    _write_cfg(tmp_path, {"chat_template": ""})
    (tmp_path / "processor_config.json").write_text(
        json.dumps({"image_processor_type": "Gemma3pImageProcessor"}),
        encoding="utf-8",
    )
    # 일부러 .jinja 안 만듬
    assert vllm_server._has_chat_template(str(tmp_path)) is False


def test_command_appends_chat_template_when_jinja_present(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """``_command()`` 가 .jinja 파일을 발견하면 vLLM 인자로 자동 wire."""
    _write_cfg(tmp_path, {"model_max_length": 8192})
    jinja = tmp_path / "chat_template.jinja"
    jinja.write_text("{{ messages }}", encoding="utf-8")
    monkeypatch.setattr(vllm_server.settings, "gemma_model_dir", str(tmp_path))

    cmd = vllm_server._command()
    assert "--chat-template" in cmd
    idx = cmd.index("--chat-template")
    assert cmd[idx + 1] == str(jinja)


def test_command_omits_chat_template_arg_when_no_jinja(
    tmp_path: pathlib.Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """텍스트 전용 (Gemma 2/3, Llama 3 등) 은 tokenizer_config 의 인라인
    chat_template 만 사용 — vLLM 인자에 ``--chat-template`` 가 붙으면 안 됨."""
    _write_cfg(tmp_path, {"chat_template": "{{ messages }}"})
    monkeypatch.setattr(vllm_server.settings, "gemma_model_dir", str(tmp_path))

    cmd = vllm_server._command()
    assert "--chat-template" not in cmd
