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
