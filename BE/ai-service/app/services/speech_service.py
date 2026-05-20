"""Speech service — script refinement, G2P, pronunciation evaluation.

WS3 (Feedback Hybrid):

* The pronunciation evaluation path now follows a *hybrid* rule + LLM
  strategy. Upstream (speech-worker) emits rule-based ``WordFeedback``
  entries together with a phoneme-level diagnosis (canonical / realized /
  errorForm / l1Signature / posterior). This service augments that with
  an LLM pass that:
    - fills in messages for words where the rule layer was silent;
    - rewrites generic / verbose rule output into a single learner-
      friendly Korean sentence;
    - keeps the diagnostic classification attached to each message so the
      FE can branch on UX type.

* Failure modes (quota / malformed JSON / empty response) **must not**
  return an empty ``feedback: []``. They fall back to a rule-derived
  generic message, so the user always sees something actionable. The
  policy is encoded in :func:`_fallback_feedback`.

The legacy ``evaluate_pronunciation`` entry point (g2p-only, no phoneme
diagnosis) is kept for the non-Kafka HTTP route that hasn't migrated yet;
new callers should use :func:`augment_word_results`.
"""

from __future__ import annotations

import json
import re
import time
from functools import lru_cache
from typing import Any

from g2pk2 import G2p
from pydantic import ValidationError

from app.common.logging import get_logger
from app.models.speech import (
    PhonemeResult,
    PronunciationResult,
    ScriptRefineResult,
    WordFeedback,
    WordFeedbackContext,
    WordPronunciationResult,
)
from app.services.google_genai_client import generate_text

logger = get_logger(__name__)


def _classify_llm_parse_failure(raw: str, items: list[dict[str, Any]]) -> str:
    """Classify why ``_parse_llm_json`` produced an empty/short item list.

    Returned values are stable enums for log aggregation:
    - "empty": LLM returned blank / whitespace only
    - "non_json": the response has no balanced JSON fragment
    - "malformed": JSON parsed but items list ended up empty (schema drift)
    """
    if not raw or not raw.strip():
        return "empty"
    # Reuse the SAME fence-stripper as ``_parse_llm_json`` so the classifier can
    # never diverge from the parser. The old inline ``split("```", 2)[-1]`` took
    # the text AFTER the closing fence — which is empty for a complete
    # ```json … ``` block — so a perfectly valid fenced response was misreported
    # as "empty" and its already-parsed ``items`` were discarded by the caller's
    # ``parse_status == "ok"`` gate. gemini-2.5-flash fences its JSON often, so
    # this silently zeroed out LLM feedback (sources.llm=0) on most utterances.
    stripped = _strip_code_fence(raw)
    if not stripped:
        return "empty"
    if "{" not in stripped and "[" not in stripped:
        return "non_json"
    if not items:
        return "malformed"
    return "ok"


_SPELL_CHECK_SYSTEM_INSTRUCTION = (
    "당신은 한국어 맞춤법 교정 전문가입니다. "
    "입력된 텍스트의 오탈자와 띄어쓰기를 교정하여 교정된 텍스트만 반환하세요. "
    "설명이나 추가 텍스트 없이 교정된 텍스트만 출력하세요."
)


async def refine_script(input_text: str) -> ScriptRefineResult:
    processed = await generate_text(
        prompt=input_text,
        system_instruction=_SPELL_CHECK_SYSTEM_INSTRUCTION,
        temperature=0.1,
    )
    return ScriptRefineResult(original=input_text, processed=processed.strip())


@lru_cache(maxsize=1)
def _get_g2p() -> G2p:
    return G2p()


def get_pronunciation(input_text: str) -> PronunciationResult:
    g2p = _get_g2p()
    pronunciation = g2p(input_text)
    return PronunciationResult(original=input_text, pronunciation=pronunciation)


# ---------------------------------------------------------------------------
# Hybrid pronunciation feedback (WS3)
# ---------------------------------------------------------------------------


_PRONUNCIATION_FEEDBACK_INSTRUCTION = """\
당신은 한국어 발음 교정 전문가입니다. 외국인 학습자가 자신의 발음 오류를 이해하고 교정할 수 있도록 따뜻하고 친절한 한국어 피드백을 한 줄로 제공하세요.

[입력 형식]
각 어절(word)마다 아래 정보가 주어집니다:
- original: 원문 어절
- standardPronunciation: 표준발음 (한글)
- userPronunciation: 사용자가 실제로 발음한 결과 (한글)
- ruleFeedback: 룰 기반 1차 피드백(이미 생성된 피드백이 있을 수 있음)
- diagnosis: 음소(phoneme) 단위 오류 진단 목록.
    각 항목: {syllableIndex, canonical, realized, errorForm, l1Signature, posterior}
    canonical/realized는 이미 한글 자모(예: "ㄱ", "ㄴ", "ㅏ")로 변환되어 들어옵니다. 그대로 인용하세요 — 별도 변환이 필요 없습니다.

[작업]
1) ruleFeedback이 비어있거나 빈약한(매우 일반적인) 오류에 대해 학습자 친화적 한국어 한 줄 피드백을 새로 생성하세요.
2) l1Signature 정보가 있으면 그 모국어 간섭을 활용한 맞춤 조언을 우선하세요(예: ZH_VOWEL_EO_O_MERGER → 중국어 학습자의 ㅓ↔ㅗ 혼동).
3) ruleFeedback의 문장이 학습자에게 어렵거나 두 줄 이상이면 한 줄로 다듬어 주세요.
4) 출력은 반드시 아래 JSON 스키마만 따르고 다른 텍스트는 출력하지 마세요.

[출력 JSON 스키마]
{
  "items": [
    {
      "wordIndex": <int>,
      "syllableIndex": <int|null>,
      "type": <한국어 발음 규칙명 또는 오류 유형>,
      "content": <학습자 친화 한 줄 피드백>,
      "severity": <"info"|"warn"|"error">
    }
  ]
}

[필수 규칙]
- content(학습자가 읽을 문장)에는 한글 자모(ㄱ, ㄴ, ㅏ 등)만 사용하세요. k0·nn·ll·aa·c0 같은 영문 음소 코드(K-SAMPA)나 ZH_VOWEL_EO_O_MERGER 같은 내부 코드를 content에 절대 노출하지 마세요. 학습자는 이를 이해하지 못합니다.
- 모국어 간섭(l1Signature)이나 오류 유형(errorForm)은 한국어로 풀어 설명하세요.

오류가 없거나 보강할 필요가 없으면 items는 빈 배열로 반환하세요.
"""


# ---------------------------------------------------------------------------
# K-SAMPA 출력 안전망
# ---------------------------------------------------------------------------
# speech-worker는 진단 음소를 이미 한글 자모로 변환해 보낸다(``ksampa_to_jamo``).
# 하지만 LLM이 생성하는 ``content`` 는 별도 텍스트라, 프롬프트 지시를 어기고
# K-SAMPA 코드(k0/nn/ll …)를 노출할 수 있다. 사용자에게 영문 음소 코드가 새는
# 것을 막는 최종 방어선으로, 단독 K-SAMPA 토큰을 한글 자모로 치환한다.
# (templates.py / k_sampa_inverse.py 의 매핑과 동일 — 36 음소 전부 커버.)
_KSAMPA_TO_JAMO_DISPLAY: dict[str, str] = {
    "k0": "ㄱ", "kk": "ㄲ", "kh": "ㅋ",
    "t0": "ㄷ", "tt": "ㄸ", "th": "ㅌ",
    "p0": "ㅂ", "pp": "ㅃ", "ph": "ㅍ",
    "c0": "ㅈ", "cc": "ㅉ", "ch": "ㅊ",
    "s0": "ㅅ", "ss": "ㅆ", "hh": "ㅎ",
    "nn": "ㄴ", "mm": "ㅁ", "ng": "ㅇ", "ll": "ㄹ",
    "aa": "ㅏ", "ee": "ㅔ", "ii": "ㅣ", "oo": "ㅗ",
    "uu": "ㅜ", "vv": "ㅓ", "xx": "ㅡ",
    "ya": "ㅑ", "ye": "ㅖ", "yo": "ㅛ", "yu": "ㅠ", "yv": "ㅕ",
    "wa": "ㅘ", "we": "ㅞ", "wi": "ㅟ", "wv": "ㅝ", "xi": "ㅢ",
}  # fmt: skip

# 한글은 Python ``\w`` 에 포함돼 영문↔한글 사이엔 ``\b`` 가 서지 않는다(예:
# "받침 nn을"). 그래서 단어경계 대신 "앞뒤가 ASCII 영숫자가 아님"으로 토큰을
# 격리해 한글에 바로 붙은 코드도 잡는다. 긴 토큰 우선 정렬은 불필요(모두 2자).
#
# ``(?:…)+`` 로 *연쇄* 토큰을 한 번에 잡는다: LLM이 음소를 하나씩 띄우지 않고
# 발음열을 통째로 뱉으면(예: "aannyvng", "k0t0") 단독 토큰 정규식은 내부 토큰이
# 양옆 ASCII에 막혀 매칭에 실패해 통째로 새던 갭을 막는다. 모든 토큰이 정확히
# 2자라 매칭된 런은 항상 짝수 길이 → 2자씩 끊으면 각 조각이 유효 토큰.
_KSAMPA_TOKEN_RE = re.compile(
    r"(?<![A-Za-z0-9])((?:" + "|".join(_KSAMPA_TO_JAMO_DISPLAY) + r")+)(?![A-Za-z0-9])"
)


def _sanitize_ksampa(text: str) -> str:
    """LLM이 노출한 K-SAMPA 토큰(단독·연쇄 모두)을 한글 자모로 치환(출력 후처리 안전망)."""
    if not text:
        return text

    def _replace_run(m: re.Match[str]) -> str:
        run = m.group(1)
        return "".join(
            _KSAMPA_TO_JAMO_DISPLAY[run[i : i + 2]] for i in range(0, len(run), 2)
        )

    return _KSAMPA_TOKEN_RE.sub(_replace_run, text)


def _to_jamo_token(tok: str | None) -> str | None:
    """단일 음소 토큰을 한글 자모로 정규화. 이미 한글이거나 미지값이면 그대로."""
    if not tok:
        return tok
    return _KSAMPA_TO_JAMO_DISPLAY.get(tok, tok)


def _diag_payload(d: PhonemeResult) -> dict[str, Any]:
    """LLM 프롬프트용 진단 dict — canonical/realized를 한글 자모로 정규화.

    speech-worker는 이미 한글로 변환해 보내지만, 레거시/다른 producer가
    K-SAMPA를 실어 보낼 수 있어 여기서 한 번 더 못박는다. 그래야 프롬프트가
    "canonical은 한글"이라고 단언할 수 있고, LLM이 흉내 낼 K-SAMPA 입력
    자체가 사라진다.
    """
    dd = d.model_dump(exclude_none=True)
    if "canonical" in dd:
        dd["canonical"] = _to_jamo_token(dd["canonical"])
    if "realized" in dd:
        dd["realized"] = _to_jamo_token(dd["realized"])
    return dd


def _phoneme_results_from_word(word: Any) -> list[PhonemeResult]:
    """Coerce a wordResults entry's phonemeResults into PhonemeResult list.

    speech-worker may emit `phonemeResults` as dicts (after JSON round-trip).
    The ai-service consumer doesn't always re-validate, so we normalize here.
    """
    raw = getattr(word, "phonemeResults", None)
    if raw is None and isinstance(word, dict):
        raw = word.get("phonemeResults")
    if not raw:
        return []
    out: list[PhonemeResult] = []
    for r in raw:
        if isinstance(r, PhonemeResult):
            out.append(r)
            continue
        try:
            out.append(PhonemeResult.model_validate(r))
        except ValidationError:
            continue
    return out


def _word_feedback_from_word(word: Any) -> list[WordFeedback]:
    raw = getattr(word, "feedback", None)
    if raw is None and isinstance(word, dict):
        raw = word.get("feedback")
    if not raw:
        return []
    out: list[WordFeedback] = []
    for f in raw:
        if isinstance(f, WordFeedback):
            out.append(f)
            continue
        try:
            out.append(WordFeedback.model_validate(f))
        except ValidationError:
            continue
    return out


def _build_llm_payload(words: list[WordFeedbackContext]) -> str:
    """Render a deterministic JSON payload for the LLM prompt.

    Keeping the payload strictly machine-readable forces the LLM to
    cross-reference syllableIndex / l1Signature instead of inventing
    them — which is the failure mode the legacy prompt produced.
    """
    payload = {
        "words": [
            {
                "wordIndex": i,
                "original": w.original,
                "standardPronunciation": w.standardPronunciation,
                "userPronunciation": w.userPronunciation,
                "isCorrect": w.isCorrect,
                "ruleFeedback": [
                    {"type": f.type, "content": f.content} for f in w.ruleFeedback
                ],
                "diagnosis": [_diag_payload(d) for d in w.diagnosis],
            }
            for i, w in enumerate(words)
        ]
    }
    return json.dumps(payload, ensure_ascii=False, indent=2)


def _strip_code_fence(raw: str) -> str:
    raw = raw.strip()
    if raw.startswith("```"):
        # ```json … ``` or ``` … ```
        parts = raw.split("```")
        if len(parts) >= 3:
            inner = parts[1]
            if inner.startswith("json"):
                inner = inner[4:]
            return inner.strip()
    return raw


def _parse_llm_json(raw: str) -> list[dict[str, Any]]:
    """Parse the LLM response into a list of item dicts.

    Tolerates ```fences```, leading/trailing whitespace, and both the
    object-with-items and bare-array shapes.
    """
    cleaned = _strip_code_fence(raw)
    if not cleaned:
        return []
    try:
        data = json.loads(cleaned)
    except json.JSONDecodeError:
        # Salvage: try the largest balanced JSON object/array in the text.
        start = min(
            (i for i in (cleaned.find("{"), cleaned.find("[")) if i >= 0),
            default=-1,
        )
        if start < 0:
            return []
        try:
            data = json.loads(cleaned[start:])
        except json.JSONDecodeError:
            return []
    if isinstance(data, dict):
        items = data.get("items", [])
    elif isinstance(data, list):
        items = data
    else:
        items = []
    return [it for it in items if isinstance(it, dict)]


def _fallback_feedback(word: WordFeedbackContext) -> list[WordFeedback]:
    """Return at least one message even when both rule and LLM produce
    nothing — never let the wordResults entry go silent.

    Order of preference:
      1. Whatever rule layer already produced (passthrough).
      2. A generic message derived from the phoneme-level diagnosis when
         we have one.
      3. A flat "다시 또렷이 발음해 보세요" prompt.
    """
    if word.ruleFeedback:
        return list(word.ruleFeedback)
    if word.diagnosis:
        diag = word.diagnosis[0]
        if diag.canonical or diag.realized:
            content = (
                f"{word.original} 부근의 발음이 다르게 들렸어요. "
                f"표준발음 [{word.standardPronunciation}]을 참고해 다시 또렷이 발음해 보세요."
            )
            return [
                WordFeedback(
                    type="발음 차이",
                    content=content,
                    severity="info",
                    syllableIndex=diag.syllableIndex,
                    canonical=_to_jamo_token(diag.canonical),
                    realized=_to_jamo_token(diag.realized),
                    l1Signature=diag.l1Signature,
                    errorForm=diag.errorForm,
                    source="fallback",
                )
            ]
    return [
        WordFeedback(
            type="발음 차이",
            content=f"{word.original}을(를) 조금 더 또렷이 발음해 보세요.",
            severity="info",
            source="fallback",
        )
    ]


def _coerce_llm_items_to_feedback(
    items: list[dict[str, Any]],
    contexts: list[WordFeedbackContext],
) -> dict[int, list[WordFeedback]]:
    """Group LLM items by wordIndex into WordFeedback lists.

    Items that don't reference a known wordIndex are dropped silently;
    the rule layer's output still surfaces them via fallback.
    """
    grouped: dict[int, list[WordFeedback]] = {}
    for it in items:
        try:
            word_index = int(it.get("wordIndex"))
        except (TypeError, ValueError):
            continue
        if word_index < 0 or word_index >= len(contexts):
            continue
        content = (it.get("content") or "").strip()
        if not content:
            continue
        # 안전망: LLM이 프롬프트 지시를 어기고 K-SAMPA 코드를 노출하면 한글로 치환.
        content = _sanitize_ksampa(content)
        syllable_index = it.get("syllableIndex")
        try:
            syllable_index = (
                int(syllable_index) if syllable_index is not None else None
            )
        except (TypeError, ValueError):
            syllable_index = None
        # Look up matching diagnosis on the source context to carry the
        # classification fields forward.
        ctx = contexts[word_index]
        diag: PhonemeResult | None = None
        if syllable_index is not None:
            diag = next(
                (
                    d
                    for d in ctx.diagnosis
                    if d.syllableIndex == syllable_index
                ),
                None,
            )
        if diag is None and ctx.diagnosis:
            diag = ctx.diagnosis[0]
        fb = WordFeedback(
            type=(it.get("type") or "발음 차이").strip() or "발음 차이",
            content=content,
            severity=(it.get("severity") or "info"),
            syllableIndex=syllable_index,
            errorForm=diag.errorForm if diag else None,
            l1Signature=diag.l1Signature if diag else None,
            canonical=_to_jamo_token(diag.canonical) if diag else None,
            realized=_to_jamo_token(diag.realized) if diag else None,
            source="llm",
        )
        grouped.setdefault(word_index, []).append(fb)
    return grouped


def _dedupe_feedback(items: list[WordFeedback]) -> list[WordFeedback]:
    """Drop duplicates that share syllableIndex+content prefix.

    LLM occasionally restates a rule message verbatim; the FE then sees
    the same advice twice. Drop the second occurrence while keeping the
    one with the richer classification.
    """
    seen: dict[tuple[int | None, str], WordFeedback] = {}
    for fb in items:
        key = (fb.syllableIndex, fb.content[:40])
        prev = seen.get(key)
        if prev is None:
            seen[key] = fb
            continue
        # Prefer the entry that already has l1Signature set.
        if prev.l1Signature is None and fb.l1Signature is not None:
            seen[key] = fb
    # Preserve original ordering of first appearances.
    out: list[WordFeedback] = []
    seen_keys: set[tuple[int | None, str]] = set()
    for fb in items:
        key = (fb.syllableIndex, fb.content[:40])
        chosen = seen[key]
        if key in seen_keys:
            continue
        seen_keys.add(key)
        out.append(chosen)
    return out


async def augment_word_results(
    word_results: list[Any],
    *,
    input_text: str | None = None,
    recognized_text: str | None = None,
) -> list[WordPronunciationResult]:
    """Hybrid rule + LLM augmentation for one utterance's wordResults.

    ``word_results`` may be either ``WordPronunciationResult`` instances
    (already validated) or plain dicts coming off Kafka. Returned list is
    always validated. The function preserves rule-produced feedback and
    only *adds* LLM-generated messages where rules were silent.

    Failure of the LLM call (quota / network / malformed JSON) is logged
    and absorbed: every word still ends up with at least one feedback
    entry via :func:`_fallback_feedback`.
    """
    logger.info(
        "augment.start",
        extra={"wordCount": len(word_results)},
    )

    # Normalize wordResults → list[WordPronunciationResult]
    normalized: list[WordPronunciationResult] = []
    dropped = 0
    for w in word_results:
        if isinstance(w, WordPronunciationResult):
            normalized.append(w)
            continue
        try:
            normalized.append(WordPronunciationResult.model_validate(w))
        except ValidationError as exc:
            dropped += 1
            logger.warning(
                "augment.drop_malformed_word",
                extra={"errorCount": len(exc.errors())},
            )
    if not normalized:
        logger.info(
            "augment.done",
            extra={
                "wordCount": 0,
                "dropped": dropped,
                "sources": {"rule": 0, "llm": 0, "fallback": 0},
            },
        )
        return []

    # Build per-word LLM context.
    contexts: list[WordFeedbackContext] = []
    for w in normalized:
        contexts.append(
            WordFeedbackContext(
                original=w.original,
                standardPronunciation=w.standardPronunciation,
                userPronunciation=w.userPronunciation,
                isCorrect=w.isCorrect,
                ruleFeedback=_word_feedback_from_word(w),
                diagnosis=_phoneme_results_from_word(w),
            )
        )

    # Issue the LLM call only when there's something to augment — at least
    # one word is incorrect or has a non-empty diagnosis. Otherwise we
    # skip the network round-trip.
    needs_llm = any(
        (not c.isCorrect) or c.diagnosis
        for c in contexts
    )
    grouped_llm: dict[int, list[WordFeedback]] = {}
    if needs_llm:
        prompt = _build_llm_payload(contexts)
        started = time.perf_counter()
        try:
            raw = await generate_text(
                prompt=prompt,
                system_instruction=_PRONUNCIATION_FEEDBACK_INSTRUCTION,
                temperature=0.2,
                max_output_tokens=2048,
            )
            elapsed_ms = round((time.perf_counter() - started) * 1000.0)
            items = _parse_llm_json(raw)
            parse_status = _classify_llm_parse_failure(raw, items)
            if parse_status == "ok":
                grouped_llm = _coerce_llm_items_to_feedback(items, contexts)
                logger.info(
                    "augment.llm_ok",
                    extra={
                        "latencyMs": elapsed_ms,
                        "itemsParsed": len(items),
                        "wordsCovered": len(grouped_llm),
                    },
                )
            else:
                logger.warning(
                    "augment.llm_parse_fail",
                    extra={
                        "latencyMs": elapsed_ms,
                        "failureMode": parse_status,
                        "rawLength": len(raw) if raw else 0,
                    },
                )
        except Exception as exc:  # noqa: BLE001 — broad catch by design
            # Any LLM failure (quota, transport, JSON) falls through to
            # rule + fallback; never bubble up to break the request.
            elapsed_ms = round((time.perf_counter() - started) * 1000.0)
            logger.warning(
                "augment.llm_http_fail",
                exc_info=True,
                extra={
                    "latencyMs": elapsed_ms,
                    "errorType": type(exc).__name__,
                },
            )

    # Combine rule + LLM per word.
    augmented: list[WordPronunciationResult] = []
    source_counts = {"rule": 0, "llm": 0, "fallback": 0}
    for i, (orig, ctx) in enumerate(zip(normalized, contexts)):
        combined = list(ctx.ruleFeedback)
        combined.extend(grouped_llm.get(i, []))
        if not combined:
            # 정발음(isCorrect=True)은 피드백이 비어 있는 게 정상이다. fallback은
            # '오류가 있는데도' 룰/LLM이 메시지를 못 채운 경우의 최후 수단이므로
            # 틀린 단어에만 부착한다. (정발음에 "조금 더 또렷이…"가 붙던 버그 수정)
            if not ctx.isCorrect:
                combined = _fallback_feedback(ctx)
        combined = _dedupe_feedback(combined)
        # Tally per-feedback source for the summary log.
        for fb in combined:
            key = fb.source if fb.source in source_counts else "rule"
            source_counts[key] += 1
        augmented.append(
            WordPronunciationResult(
                original=orig.original,
                standardPronunciation=orig.standardPronunciation,
                userPronunciation=orig.userPronunciation,
                isCorrect=orig.isCorrect,
                feedback=combined,
                phonemeResults=orig.phonemeResults or ctx.diagnosis or None,
                notice=orig.notice,
            )
        )

    logger.info(
        "augment.done",
        extra={
            "wordCount": len(augmented),
            "dropped": dropped,
            "llmInvoked": needs_llm,
            "sources": source_counts,
        },
    )
    return augmented


# ---------------------------------------------------------------------------
# Legacy g2p-only path (kept for endpoints that haven't migrated yet)
# ---------------------------------------------------------------------------


async def _generate_word_feedback(
    original: str, std_pron: str, user_pron: str
) -> list[WordFeedback]:
    """Legacy single-word LLM call. Retained for compatibility with the
    g2p-text-only endpoint. New callers should use ``augment_word_results``.
    """
    ctx = WordFeedbackContext(
        original=original,
        standardPronunciation=std_pron,
        userPronunciation=user_pron,
        isCorrect=False,
        ruleFeedback=[],
        diagnosis=[],
    )
    prompt = _build_llm_payload([ctx])
    started = time.perf_counter()
    try:
        response = await generate_text(
            prompt=prompt,
            system_instruction=_PRONUNCIATION_FEEDBACK_INSTRUCTION,
            temperature=0.2,
            max_output_tokens=1024,
        )
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        items = _parse_llm_json(response)
        grouped = _coerce_llm_items_to_feedback(items, [ctx])
        out = grouped.get(0, [])
        if not out:
            out = _fallback_feedback(ctx)
        logger.info(
            "augment.legacy_llm_ok",
            extra={"latencyMs": elapsed_ms, "itemsParsed": len(items)},
        )
        return out
    except Exception as exc:  # noqa: BLE001 — never silently empty
        elapsed_ms = round((time.perf_counter() - started) * 1000.0)
        logger.warning(
            "augment.legacy_llm_fail",
            exc_info=True,
            extra={"latencyMs": elapsed_ms, "errorType": type(exc).__name__},
        )
        return _fallback_feedback(ctx)


async def evaluate_pronunciation(
    input_text: str, user_text: str
) -> list[WordPronunciationResult]:
    """G2P-based diff path. No phoneme-level diagnosis available — uses
    the legacy LLM helper. Kept for the standalone /speech HTTP endpoints
    that haven't moved to the speech-worker pipeline yet.
    """
    g2p = _get_g2p()
    input_words = input_text.split()
    user_words = user_text.split()

    results: list[WordPronunciationResult] = []
    for i, word in enumerate(input_words):
        std_pron = g2p(word)
        user_word = user_words[i] if i < len(user_words) else ""
        user_pron = g2p(user_word) if user_word else ""
        is_correct = std_pron == user_pron
        feedback = (
            await _generate_word_feedback(word, std_pron, user_pron)
            if not is_correct
            else []
        )
        results.append(
            WordPronunciationResult(
                original=word,
                standardPronunciation=std_pron,
                userPronunciation=user_pron,
                isCorrect=is_correct,
                feedback=feedback,
            )
        )
    return results
