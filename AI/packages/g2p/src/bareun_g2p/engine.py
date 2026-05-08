"""g2pk2 trace-extraction core.

g2pk2 internally tracks which 표준발음법 rule_id is applied at every step but
only emits it via stdout when ``verbose=True``. We need the rule_ids as
structured data to populate :class:`RuleTrace`, so we install two
monkey-patches at import time:

1. The module-level ``rule_id2text`` dicts in ``g2pk2.special`` and
   ``g2pk2.regular`` — and the factory ``g2pk2.utils.get_rule_id2text`` used
   by ``g2pk2.G2p()`` for table.csv — are replaced so each rule's
   description becomes a sentinel marker ``__RID__<id>``.
2. ``g2pk2.utils.gloss`` (the verbose reporter) is replaced with a
   collector that pulls the markers out of the rule string and appends a
   :class:`TraceStep` to a per-call list held in a :class:`ContextVar`.

The patches don't change g2pk2's behavior — gloss was already a no-op
unless ``verbose=True``. We just route its arguments somewhere useful.

Public surface:
    install_patches()  — idempotent; call once before constructing G2p()
    trace_g2p(g2p, text) -> (surface, [TraceStep, ...])
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass

import g2pk2  # noqa: F401  — ensures submodules below resolve
import g2pk2.g2pk2 as _g2pk2_main
import g2pk2.regular as _g2pk2_regular
import g2pk2.special as _g2pk2_special
import g2pk2.utils as _g2pk2_utils
from g2pk2 import G2p
from g2pk2.utils import compose

_RID_RE = re.compile(r"__RID__([0-9.]+)")
_NOOP_TAG_RE = re.compile(r"/[EJPB]")

_patches_installed = False


@dataclass(frozen=True)
class TraceStep:
    """One rewrite emitted by g2pk2.

    ``rule_ids`` follows g2pk2's own taxonomy — strings like ``"18"``,
    ``"12.4"``, ``"10.1"``. Mapping to our :class:`PhonologicalProcess`
    enum lives in :mod:`bareun_g2p.taxonomy_map`. A single step may carry
    multiple rule_ids when the table.csv cell encodes a composite
    transformation (e.g. coda neutralization + tensification in one
    rewrite).
    """

    rule_ids: tuple[str, ...]
    before: str  # composed Hangul (post-compose())
    after: str
    before_jamo: str  # raw jamo string as g2pk2 sees it
    after_jamo: str


_TRACE: ContextVar[list[TraceStep] | None] = ContextVar("g2p_trace", default=None)


def _patched_gloss(verbose, out, inp, rule):  # signature mirrors g2pk2.utils.gloss
    """Drop-in replacement for g2pk2.utils.gloss.

    Mirrors the original "skip noop" guard so we don't record steps that
    didn't rewrite anything (modulo the /[EJPB] morphological tags g2pk2
    strips post-hoc). The ``verbose`` flag is intentionally ignored; we
    always collect when a trace context is active.
    """
    if out == inp or out == _NOOP_TAG_RE.sub("", inp):
        return
    trace = _TRACE.get()
    if trace is None:
        return
    rule_ids = tuple(_RID_RE.findall(rule)) if rule else ()
    trace.append(
        TraceStep(
            rule_ids=rule_ids,
            before=compose(inp),
            after=compose(out),
            before_jamo=inp,
            after_jamo=out,
        )
    )


def install_patches() -> None:
    """Install the rule_id2text + gloss monkey-patches. Idempotent."""
    global _patches_installed
    if _patches_installed:
        return

    original = _g2pk2_utils.get_rule_id2text()
    replacement = {rid: f"__RID__{rid}" for rid in original}

    def _patched_get_rule_id2text():
        return dict(replacement)

    # G2p.__init__ calls get_rule_id2text() to build self.rule2text used
    # by the table.csv loop. Patch both module bindings to be safe.
    _g2pk2_utils.get_rule_id2text = _patched_get_rule_id2text
    _g2pk2_main.get_rule_id2text = _patched_get_rule_id2text

    # special.py and regular.py both did `rule_id2text = get_rule_id2text()`
    # at import time, so they each hold a private dict reference. Mutate
    # in place instead of rebinding the attribute (which would leave the
    # functions pointing at the old dict).
    _g2pk2_special.rule_id2text.clear()
    _g2pk2_special.rule_id2text.update(replacement)
    _g2pk2_regular.rule_id2text.clear()
    _g2pk2_regular.rule_id2text.update(replacement)

    # gloss is import-by-name in three places; rebind each.
    _g2pk2_utils.gloss = _patched_gloss
    _g2pk2_special.gloss = _patched_gloss
    _g2pk2_regular.gloss = _patched_gloss
    _g2pk2_main.gloss = _patched_gloss

    _patches_installed = True


def trace_g2p(g2p: G2p, text: str) -> tuple[str, list[TraceStep]]:
    """Run ``g2p(text)`` and return ``(surface, trace_steps)``.

    Uses a ContextVar token so concurrent calls don't trample each
    other's traces. ``install_patches()`` must have been called at least
    once before this — typically done at module import via
    :mod:`bareun_g2p.frontend`.
    """
    if not _patches_installed:
        raise RuntimeError(
            "install_patches() must be called before trace_g2p(). "
            "Importing bareun_g2p.frontend handles this automatically."
        )
    token = _TRACE.set([])
    try:
        result = g2p(text, descriptive=False, group_vowels=False, to_syl=True)
        return result, list(_TRACE.get() or [])
    finally:
        _TRACE.reset(token)


__all__ = ["TraceStep", "install_patches", "trace_g2p"]
