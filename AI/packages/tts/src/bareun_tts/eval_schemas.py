"""Pydantic schemas for TTS pronunciation-evaluation test cases.

Kept outside `bareun_common.schemas` so the runtime pipeline contract stays
stable. `rule_id` semantics align with `bareun_common.schemas.RuleTrace`.
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field, field_validator, model_validator

from bareun_tts.taxonomy import OOV_CATEGORIES, PRIORITIES, STANDARD_RULE_IDS, TAXONOMY_VERSION

TTSTestTier = Literal["word", "phrase", "sentence"]
Priority = Literal["P0", "P1", "P2"]


class PronunciationVariant(BaseModel):
    """One accepted pronunciation of a test-case input.

    A case may carry multiple variants when 표준 발음법 admits both 원칙 and
    허용 forms (see docs/models/tts-pronunciation-taxonomy.md §2.5). The evaluator
    accepts the SUT output if it matches any variant; reports distinguish
    which variant matched.
    """

    pronunciation: str  # 한글 surface, e.g. "궁민"
    phoneme_seq: str  # jamo-separated, e.g. "ㄱㅜㅇ ㅁㅣㄴ"
    is_principal: bool
    legal_basis: str | None = None  # e.g. "제5항 다만", "제28항"
    note: str | None = None


class TTSTestCase(BaseModel):
    case_id: str
    text: str  # orthographic (문어) input
    tier: TTSTestTier
    variants: list[PronunciationVariant] = Field(min_length=1)
    applied_rule_ids: list[str] = Field(default_factory=list)
    oov_categories: list[str] = Field(default_factory=list)
    is_oov: bool
    priority: Priority
    notes: str | None = None
    source: str | None = None

    @field_validator("applied_rule_ids")
    @classmethod
    def _check_rule_ids(cls, v: list[str]) -> list[str]:
        unknown = [r for r in v if r not in STANDARD_RULE_IDS]
        if unknown:
            raise ValueError(f"unknown rule_id(s): {unknown}")
        return v

    @field_validator("oov_categories")
    @classmethod
    def _check_oov_categories(cls, v: list[str]) -> list[str]:
        unknown = [c for c in v if c not in OOV_CATEGORIES]
        if unknown:
            raise ValueError(f"unknown oov category(ies): {unknown}")
        return v

    @field_validator("priority")
    @classmethod
    def _check_priority(cls, v: str) -> str:
        # Redundant with Literal but surfaces a clearer message when a YAML
        # edit sneaks in a bad value that bypasses the literal check somehow.
        if v not in PRIORITIES:
            raise ValueError(f"priority must be one of {PRIORITIES}, got {v!r}")
        return v

    @model_validator(mode="after")
    def _check_invariants(self) -> TTSTestCase:
        principals = sum(1 for variant in self.variants if variant.is_principal)
        if principals != 1:
            raise ValueError(
                f"case {self.case_id}: exactly one variant must have is_principal=True "
                f"(found {principals})"
            )
        if self.is_oov != bool(self.oov_categories):
            raise ValueError(
                f"case {self.case_id}: is_oov ({self.is_oov}) must equal "
                f"bool(oov_categories) ({bool(self.oov_categories)})"
            )
        if not self.applied_rule_ids and not self.oov_categories:
            raise ValueError(
                f"case {self.case_id}: must reference at least one rule_id or oov_category"
            )
        return self


class TTSTestSuite(BaseModel):
    name: str
    version: str = TAXONOMY_VERSION
    cases: list[TTSTestCase]

    @model_validator(mode="after")
    def _unique_case_ids(self) -> TTSTestSuite:
        seen: set[str] = set()
        dupes: list[str] = []
        for case in self.cases:
            if case.case_id in seen:
                dupes.append(case.case_id)
            seen.add(case.case_id)
        if dupes:
            raise ValueError(f"duplicate case_id(s): {sorted(set(dupes))}")
        return self
