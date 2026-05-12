"""Phoneme-level n-gram language model with stupid back-off (Brants et al.).

Trained from the K-SAMPA phoneme sequences in the combined train manifest;
used at decode time to re-score CTC beams (see ``beam_decoding.py``).

Stupid back-off scores are not normalized probabilities — they're
monotonic in true conditional likelihood and adequate for ranking
beam-search hypotheses. We avoid Kneser-Ney's per-context discount
machinery because phoneme vocabs are tiny (39 tokens) and frequencies
saturate quickly; the simpler estimator works empirically and adds no
dependency on kenlm's C++ binaries (``lmplz`` is not installed on this
host).
"""

from __future__ import annotations

import json
import math
from collections import Counter, defaultdict
from collections.abc import Iterable, Sequence
from pathlib import Path

BOS = "<s>"
EOS = "</s>"
DEFAULT_BACKOFF = 0.4


class PhonemeNgramLM:
    """N-gram phoneme LM keyed by tuple-of-tokens.

    ``score(context, token)`` returns ``log10 P(token | context)`` under
    stupid back-off — i.e. ``log10 (count(context+token) / count(context))``
    when the n-gram is seen, else ``log10 0.4 + score(shorter_context, token)``.

    Tokens missing entirely from training fall through to a small floor
    (``unk_log10``) to avoid -inf wiping out beams during decoding.
    """

    def __init__(
        self,
        order: int,
        ngrams: dict[int, Counter[tuple[str, ...]]],
        unigram_total: int,
        vocab_size: int,
        backoff: float = DEFAULT_BACKOFF,
        unk_log10: float = -7.0,
    ) -> None:
        self.order = order
        self.ngrams = ngrams
        self.unigram_total = unigram_total
        self.vocab_size = vocab_size
        self.backoff = backoff
        self.log_backoff = math.log10(backoff)
        self.unk_log10 = unk_log10

    # ------------------------------------------------------------------
    # Training
    # ------------------------------------------------------------------

    @classmethod
    def from_sequences(
        cls,
        sequences: Iterable[Sequence[str]],
        order: int = 4,
        vocab_size: int | None = None,
        backoff: float = DEFAULT_BACKOFF,
    ) -> "PhonemeNgramLM":
        """Count n-grams of every order up to ``order`` from token sequences.

        Each sequence is wrapped with ``order-1`` ``<s>`` tokens and one
        ``</s>`` so the LM scores sentence-initial and sentence-final
        positions consistently.
        """
        if order < 1:
            raise ValueError("order must be >= 1")

        ngrams: dict[int, Counter[tuple[str, ...]]] = {
            n: Counter() for n in range(1, order + 1)
        }
        unigram_total = 0
        seen_tokens: set[str] = set()

        for seq in sequences:
            padded = (BOS,) * (order - 1) + tuple(seq) + (EOS,)
            seen_tokens.update(padded)
            for n in range(1, order + 1):
                ng = ngrams[n]
                for i in range(len(padded) - n + 1):
                    ng[padded[i : i + n]] += 1
            unigram_total += len(seq) + 1  # +1 for </s>

        if vocab_size is None:
            vocab_size = max(len(seen_tokens), 1)

        return cls(
            order=order,
            ngrams=ngrams,
            unigram_total=unigram_total,
            vocab_size=vocab_size,
            backoff=backoff,
        )

    # ------------------------------------------------------------------
    # Scoring
    # ------------------------------------------------------------------

    def score(self, context: Sequence[str], token: str) -> float:
        """Stupid back-off ``log10 P(token | context)``.

        ``context`` may be shorter than ``order-1`` — in that case we
        extend with ``<s>`` to satisfy the LM's history requirement.
        """
        # Snap context to the LM's history length (order-1).
        target = self.order - 1
        ctx = list(context)
        if len(ctx) < target:
            ctx = [BOS] * (target - len(ctx)) + ctx
        elif len(ctx) > target:
            ctx = ctx[-target:]

        # Walk from full-order to unigram with back-off discount each step.
        backoff_steps = 0
        while True:
            n = len(ctx) + 1
            ng = ctx + [token]
            if self.ngrams[n].get(tuple(ng), 0) > 0:
                num = self.ngrams[n][tuple(ng)]
                den_n = n - 1
                if den_n == 0:
                    # Unigram: count(token) / total
                    return (
                        math.log10(num / self.unigram_total)
                        + backoff_steps * self.log_backoff
                    )
                den = self.ngrams[den_n].get(tuple(ctx), 0)
                if den == 0:
                    # Unobserved context but observed n-gram — shouldn't
                    # happen with consistent counts; treat as unigram.
                    pass
                else:
                    return (
                        math.log10(num / den)
                        + backoff_steps * self.log_backoff
                    )
            if not ctx:
                # Even the unigram is unseen — token is OOV under training.
                return self.unk_log10 + backoff_steps * self.log_backoff
            ctx.pop(0)
            backoff_steps += 1

    def sentence_score(self, tokens: Sequence[str]) -> float:
        """Sum of token log-probs with the LM's standard padding."""
        padded = (BOS,) * (self.order - 1) + tuple(tokens) + (EOS,)
        total = 0.0
        for i in range(self.order - 1, len(padded)):
            total += self.score(padded[i - self.order + 1 : i], padded[i])
        return total

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------

    def save(self, path: str | Path) -> None:
        """Write a compact JSON snapshot. Lossy for the n-gram-count keys
        — they're packed as ``" ".join`` strings for size."""
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "order": self.order,
            "unigram_total": self.unigram_total,
            "vocab_size": self.vocab_size,
            "backoff": self.backoff,
            "unk_log10": self.unk_log10,
            "ngrams": {
                str(n): {" ".join(k): v for k, v in self.ngrams[n].items()}
                for n in range(1, self.order + 1)
            },
        }
        path.write_text(json.dumps(payload))

    @classmethod
    def load(cls, path: str | Path) -> "PhonemeNgramLM":
        path = Path(path)
        d = json.loads(path.read_text())
        ngrams: dict[int, Counter[tuple[str, ...]]] = {}
        for n_str, m in d["ngrams"].items():
            n = int(n_str)
            ngrams[n] = Counter()
            for k, v in m.items():
                ngrams[n][tuple(k.split(" "))] = v
        return cls(
            order=d["order"],
            ngrams=ngrams,
            unigram_total=d["unigram_total"],
            vocab_size=d["vocab_size"],
            backoff=d.get("backoff", DEFAULT_BACKOFF),
            unk_log10=d.get("unk_log10", -7.0),
        )

    # ------------------------------------------------------------------
    # Quick stats helper (used by training script for sanity logging)
    # ------------------------------------------------------------------

    def stats(self) -> dict[str, int]:
        return {
            f"unique_{n}grams": len(self.ngrams[n]) for n in range(1, self.order + 1)
        }
