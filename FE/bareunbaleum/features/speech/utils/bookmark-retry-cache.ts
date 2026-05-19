/**
 * P2.11 — 오답노트 "다시 풀기" 플로우용 sessionStorage 캐시.
 *
 * 북마크 카드에서 "다시 풀기"를 누르면 ``/speech?q=<original>&from_bookmark=<id>``
 * 로 라우팅된다. speech-page-client는 ``from_bookmark`` 를 인식해 이전 발음
 * 정보를 배너로 보여줘야 하지만, BE에 GET /bookmarks/{id} 단건 API가 없어
 * 리스트 fetch + find가 필요하다. 매번 하기엔 비싸므로 페이지 이동 직전에
 * sessionStorage 에 snapshot을 적재하고 도착 측에서 꺼내 쓴다.
 *
 * - 키 prefix가 있어 한 세션 내 여러 retry도 충돌 없이 유지
 * - URL이 source of truth (id) — 캐시 miss 시 graceful 폴백 (배너만 생략)
 */
import type { SpeechBookmarkItem } from "@/features/speech/types/pronunciation-result";

const KEY_PREFIX = "bareun:bookmark-retry:";

function keyFor(id: number) {
    return `${KEY_PREFIX}${id}`;
}

function isBrowser() {
    return typeof window !== "undefined" && typeof window.sessionStorage !== "undefined";
}

/** 북마크 snapshot을 sessionStorage에 저장. SSR 환경에서는 no-op. */
export function setBookmarkRetrySnapshot(item: SpeechBookmarkItem): void {
    if (!isBrowser()) return;
    try {
        window.sessionStorage.setItem(keyFor(item.id), JSON.stringify(item));
    } catch {
        // QuotaExceeded 등은 무시 — 배너만 안 보일 뿐 기능 자체는 동작
    }
}

/** id에 해당하는 snapshot을 꺼낸다. 없거나 파싱 실패 시 null. */
export function getBookmarkRetrySnapshot(id: number): SpeechBookmarkItem | null {
    if (!isBrowser()) return null;
    try {
        const raw = window.sessionStorage.getItem(keyFor(id));
        if (!raw) return null;
        const parsed = JSON.parse(raw) as SpeechBookmarkItem;
        return parsed;
    } catch {
        return null;
    }
}

/** snapshot을 제거. retry 결과 dialog가 닫힐 때 등에서 호출. */
export function clearBookmarkRetrySnapshot(id: number): void {
    if (!isBrowser()) return;
    try {
        window.sessionStorage.removeItem(keyFor(id));
    } catch {
        // 무시
    }
}
