"""K-SAMPA 39-vocab phoneme classification tables.

Used by the diagnosis tagger to decide whether a substitution is a
consonant or vowel error, which 3-way laryngeal slot it sits in, etc.
The vocab itself is owned by ASR (``data/dataset_build/artifacts/combined/vocab.json``);
these tables only encode linguistic categories the ASR vocab doesn't.

K-SAMPA inventory (from vocab.json):
    consonants (19): k0 kk kh t0 tt th p0 pp ph c0 cc ch s0 ss hh nn mm ng ll
    vowels (17):     aa ee ii oo uu vv xx ya ye yo yu yv wa we wi wv xi
"""

from __future__ import annotations

from typing import Final, Literal

# ---------- Coarse C/V split ----------

CONSONANTS: Final[frozenset[str]] = frozenset({
    "k0", "kk", "kh", "t0", "tt", "th",
    "p0", "pp", "ph", "c0", "cc", "ch",
    "s0", "ss", "hh", "nn", "mm", "ng", "ll",
})  # fmt: skip

VOWELS: Final[frozenset[str]] = frozenset({
    "aa", "ee", "ii", "oo", "uu", "vv", "xx",
    "ya", "ye", "yo", "yu", "yv", "wa", "we", "wi", "wv", "xi",
})  # fmt: skip


# ---------- Consonant sub-categories (mirrors ConsonantSubdomain enum) ----------

# 3-way laryngeal contrast (plain / tense / aspirated). Each tuple is
# (plain, tense, aspirated). Confusion within a tuple is the canonical
# `LARYNGEAL_3WAY` error.
LARYNGEAL_TRIPLETS: Final[tuple[tuple[str, str, str], ...]] = (
    ("k0", "kk", "kh"),
    ("t0", "tt", "th"),
    ("p0", "pp", "ph"),
    ("c0", "cc", "ch"),
)

LARYNGEAL_MEMBERS: Final[frozenset[str]] = frozenset(
    p for trip in LARYNGEAL_TRIPLETS for p in trip
)

LARYNGEAL_GROUP_OF: Final[dict[str, tuple[str, str, str]]] = {
    p: trip for trip in LARYNGEAL_TRIPLETS for p in trip
}

LaryngealSlot = Literal["plain", "tense", "aspirated"]

LARYNGEAL_SLOT_OF: Final[dict[str, LaryngealSlot]] = {
    p: ("plain" if i == 0 else "tense" if i == 1 else "aspirated")
    for trip in LARYNGEAL_TRIPLETS
    for i, p in enumerate(trip)
}

# Sibilants — the s0/ss tense contrast is its own diagnostic axis (cf.
# JA_SIBILANT_TENSE_CONFUSION) so it's split out from LARYNGEAL.
SIBILANTS: Final[frozenset[str]] = frozenset({"s0", "ss"})

# The single liquid; its variant realizations (flap [ɾ] vs lateral [l],
# coda dropping, retroflex) drive LIQUID_VARIANT diagnoses.
LIQUIDS: Final[frozenset[str]] = frozenset({"ll"})

# Nasals — included for completeness; not a direct ConsonantSubdomain but
# used in coda position checks for the JA/VI nasal-coda diagnoses.
NASALS: Final[frozenset[str]] = frozenset({"nn", "mm", "ng"})

# Glottal — ㅎ. Doesn't fit any 3-way slot.
GLOTTAL: Final[frozenset[str]] = frozenset({"hh"})


# ---------- Vowel sub-categories (mirrors VowelSubdomain enum) ----------

# Pure monophthongs — single articulatory target, no glide.
MONOPHTHONGS: Final[frozenset[str]] = frozenset({
    "aa", "ee", "ii", "oo", "uu", "vv", "xx",
})  # fmt: skip

# Diphthongs / glide-onset vowels. y- and w- onsets plus the ㅢ /ɰi/.
DIPHTHONGS: Final[frozenset[str]] = frozenset({
    "ya", "ye", "yo", "yu", "yv",
    "wa", "we", "wi", "wv", "xi",
})  # fmt: skip

# Glide identity per diphthong. Used to label INSERTION when a glide is
# spuriously added (`GLIDE_INSERTION`) and to detect glide-drop errors.
GLIDE_OF: Final[dict[str, Literal["j", "w", "ɰ"]]] = {
    "ya": "j", "ye": "j", "yo": "j", "yu": "j", "yv": "j",
    "wa": "w", "we": "w", "wi": "w", "wv": "w",
    "xi": "ɰ",
}  # fmt: skip

# Monophthong nucleus underlying each diphthong (rough mapping for
# glide-drop diagnosis: `ya` realized as `aa` → glide drop).
DIPHTHONG_NUCLEUS: Final[dict[str, str]] = {
    "ya": "aa", "ye": "ee", "yo": "oo", "yu": "uu", "yv": "vv",
    "wa": "aa", "we": "ee", "wi": "ii", "wv": "vv",
    "xi": "ii",
}  # fmt: skip


# ---------- Coarse classification helpers ----------

def is_consonant(p: str) -> bool:
    return p in CONSONANTS


def is_vowel(p: str) -> bool:
    return p in VOWELS


def is_obstruent(p: str) -> bool:
    """Obstruents = stops + affricates + fricatives. Excludes nasals/liquid."""
    return p in LARYNGEAL_MEMBERS or p in SIBILANTS or p in GLOTTAL


def is_sonorant_consonant(p: str) -> bool:
    return p in NASALS or p in LIQUIDS


__all__ = [
    "CONSONANTS",
    "DIPHTHONGS",
    "DIPHTHONG_NUCLEUS",
    "GLIDE_OF",
    "GLOTTAL",
    "LARYNGEAL_GROUP_OF",
    "LARYNGEAL_MEMBERS",
    "LARYNGEAL_SLOT_OF",
    "LARYNGEAL_TRIPLETS",
    "LIQUIDS",
    "LaryngealSlot",
    "MONOPHTHONGS",
    "NASALS",
    "SIBILANTS",
    "VOWELS",
    "is_consonant",
    "is_obstruent",
    "is_sonorant_consonant",
    "is_vowel",
]
