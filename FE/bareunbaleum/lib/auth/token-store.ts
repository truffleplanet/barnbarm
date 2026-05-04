const ACCESS_TOKEN_KEY = "accessToken";
const REFRESH_TOKEN_KEY = "refreshToken";

export const AUTH_CHANGE_EVENT = "auth-change";

export type AuthTokens = {
    accessToken: string;
    refreshToken?: string;
};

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
