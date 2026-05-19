const ACCESS_TOKEN_KEY = "accessToken";
const REFRESH_TOKEN_KEY = "refreshToken";

export const AUTH_CHANGE_EVENT = "auth-change";

/**
 * Track-P — 인증이 필요한 액션에 비로그인/토큰만료 상태로 진입한 경우 발생.
 *
 * - ``reason: "missing"`` — 한 번도 로그인하지 않은 사용자가 보호된 API를 호출.
 * - ``reason: "expired"`` — 로그인했지만 refresh 가 실패해 자동 로그아웃됨.
 *
 * Header가 글로벌 listener로 이 이벤트를 받아 LoginDialog 를 열고, toast 로
 * 사용자 친화 메시지를 띄운다. 호출 site는 별도 처리 없이 catch 후 silent fail
 * 해도 무방.
 */
export const AUTH_REQUIRED_EVENT = "auth-required";

export type AuthRequiredReason = "missing" | "expired";

export type AuthTokens = {
    accessToken: string;
    refreshToken?: string;
};

export function dispatchAuthRequired(reason: AuthRequiredReason) {
    if (typeof window === "undefined") return;
    window.dispatchEvent(
        new CustomEvent<{ reason: AuthRequiredReason }>(AUTH_REQUIRED_EVENT, {
            detail: { reason },
        }),
    );
}

export function getAccessToken(): string | null {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(ACCESS_TOKEN_KEY);
}

export function getRefreshToken(): string | null {
    if (typeof window === "undefined") return null;
    return window.localStorage.getItem(REFRESH_TOKEN_KEY);
}

export function setAuthTokens(tokens: AuthTokens) {
    if (typeof window === "undefined") return;

    window.localStorage.setItem(ACCESS_TOKEN_KEY, tokens.accessToken);

    if (tokens.refreshToken) {
        window.localStorage.setItem(REFRESH_TOKEN_KEY, tokens.refreshToken);
    } else {
        window.localStorage.removeItem(REFRESH_TOKEN_KEY);
    }

    window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}

export function clearAuthTokens() {
    if (typeof window === "undefined") return;

    window.localStorage.removeItem(ACCESS_TOKEN_KEY);
    window.localStorage.removeItem(REFRESH_TOKEN_KEY);
    window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
}
