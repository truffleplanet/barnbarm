"""g2pk2 trace-extraction spike.

g2pk2 internally tracks which 표준발음법 rule_id is applied at every step but
only emits it via stdout when verbose=True. This spike replaces the
`rule_id2text` dict (so each rule's "description" is a sentinel marker
containing the rule_id) and the `gloss` reporter (so we capture the marker
into a per-call list instead of printing).

Run:
    cd AI && uv run python prototypes/g2p_trace/spike.py
"""

from __future__ import annotations

import re
from contextvars import ContextVar
from dataclasses import dataclass

import g2pk2
import g2pk2.g2pk2 as g2pk2_main
import g2pk2.regular
import g2pk2.special
import g2pk2.utils
from g2pk2 import G2p
from g2pk2.utils import compose

_RID_RE = re.compile(r"__RID__([0-9.]+)")


@dataclass
class TraceStep:
    rule_ids: list[str]
    before: str
    after: str


_TRACE: ContextVar[list[TraceStep] | None] = ContextVar("g2p_trace", default=None)


def _patched_gloss(verbose, out, inp, rule):  # signature matches g2pk2.utils.gloss
    """Drop-in replacement for g2pk2.utils.gloss.

    Mirrors the original "skip noop" guard so we don't record steps that
    didn't actually rewrite anything. Extracts every `__RID__N` marker
    from the rule string (table.csv may concatenate multiple).
    """
    if out == inp or out == re.sub(r"/[EJPB]", "", inp):
        return
    trace = _TRACE.get()
    if trace is None:
        return
    rule_ids = _RID_RE.findall(rule) if rule else []
    trace.append(
        TraceStep(
            rule_ids=rule_ids,
            before=compose(inp),
            after=compose(out),
        )
    )


def install_patches() -> None:
    original = g2pk2.utils.get_rule_id2text()
    replacement = {rid: f"__RID__{rid}" for rid in original}

    def _patched_get_rule_id2text():
        return dict(replacement)

    # Future callers (e.g. G2p().rule2text on construction).
    g2pk2.utils.get_rule_id2text = _patched_get_rule_id2text
    g2pk2_main.get_rule_id2text = _patched_get_rule_id2text

    # Already-loaded module-level dicts in special.py / regular.py.
    g2pk2.special.rule_id2text.clear()
    g2pk2.special.rule_id2text.update(replacement)
    g2pk2.regular.rule_id2text.clear()
    g2pk2.regular.rule_id2text.update(replacement)

    # gloss is import-by-name in three modules; each gets its own binding.
    g2pk2.utils.gloss = _patched_gloss
    g2pk2.special.gloss = _patched_gloss
    g2pk2.regular.gloss = _patched_gloss
    g2pk2_main.gloss = _patched_gloss


def trace_g2p(g2p: G2p, text: str) -> tuple[str, list[TraceStep]]:
    token = _TRACE.set([])
    try:
        result = g2p(text, descriptive=False, group_vowels=False, to_syl=True)
        return result, list(_TRACE.get())
    finally:
        _TRACE.reset(token)


def main() -> None:
    install_patches()
    g2p = G2p()

    samples = [
        ("국물", "비음화 18"),
        ("신라", "유음화 20"),
        ("굳이", "구개음화 17"),
        ("좋고", "격음화 12"),
        ("학교", "경음화 23"),
        ("꽃잎", "음절끝(9) + ㄴ첨가(29) + 비음화(18)"),
        ("옷이", "연음 13"),
        ("값이", "겹받침 연음 14"),
        ("좋아", "ㅎ탈락 12.4"),
        ("넓다", "겹받침 단순화 10"),
        ("밟다", "10.1 다만"),
        ("같이", "구개음화 17"),
        ("할 것을", "관형사형 -ㄹ + 경음화 27"),
    ]
    for text, note in samples:
        result, trace = trace_g2p(g2p, text)
        print(f"\n{text!r:>10s} -> {result!r}    # expected: {note}")
        if not trace:
            print("    (no rules fired)")
        for step in trace:
            ids = "/".join(step.rule_ids) if step.rule_ids else "-"
            print(f"    [{ids:>10s}] {step.before!r} -> {step.after!r}")


if __name__ == "__main__":
    main()
