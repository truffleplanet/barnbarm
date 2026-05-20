/**
 * Clears all user-scoped localStorage entries on logout so the next
 * user (or a fresh session after re-login) starts from a clean slate.
 *
 * Intentionally does NOT touch `tts_voice_id` — that key stores an
 * intentional voice preference that should survive across sessions.
 */
export function clearUserScopedStorage(): void {
    if (typeof window === "undefined") return;

    // owned by features/conversation/components/conversation-page-client.tsx
    localStorage.removeItem("conversation_session");

    // owned by features/conversation/components/conversation-page-client.tsx
    localStorage.removeItem("conversation_auto_advance");

    // owned by features/speech/components/speech-page-client.tsx
    localStorage.removeItem("speech_current_text");

    // owned by features/placement/components/placement-page-client.tsx
    localStorage.removeItem("placement_progress");
}
