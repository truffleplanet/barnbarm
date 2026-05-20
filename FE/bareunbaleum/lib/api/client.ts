import { USER_ENDPOINTS } from "./endpoints";
import type { ApiErrorPayload, ApiResponse, NormalizedApiError } from "./types";
import {
    clearAuthTokens,
    dispatchAuthRequired,
    getAccessToken,
    getRefreshToken,
    setAuthTokens,
} from "@/lib/auth/token-store";
import { reportError, reportInfo } from "@/lib/reporter";

/**
 * Track-P — 비로그인/만료 케이스 공통 에러 코드.
 *
 * - ``AUTH_REQUIRED``: 한 번도 로그인하지 않은 사용자가 보호된 API 호출. 토큰
 *   자체가 없으므로 BE 에 요청을 보내지 않고 client 단에서 즉시 throw.
 * - ``SESSION_EXPIRED``: 로그인했지만 access/refresh 가 모두 만료/거부되어
 *   자동 로그아웃 처리됨. 호출 site 는 toast 없이 silent fail 해도 된다 —
 *   Header 의 글로벌 listener 가 LoginDialog 와 toast 를 띄운다.
 */
const AUTH_REQUIRED_CODE = "AUTH_REQUIRED";
const SESSION_EXPIRED_CODE = "SESSION_EXPIRED";

/** Track-P — UI 노출용 인증 에러 메시지. */
const AUTH_REQUIRED_MESSAGE = "로그인이 필요한 기능이에요.";
const SESSION_EXPIRED_MESSAGE = "세션이 만료됐어요. 다시 로그인해 주세요.";

/**
 * Track-P — 에러가 비로그인/세션만료 케이스인지 판별. 페이지 컴포넌트가
 * inline error 노출을 스킵하고 싶을 때 사용한다.
 */
export function isAuthRequiredError(error: unknown): boolean {
    if (typeof error !== "object" || error === null) return false;
    const candidate = error as { code?: unknown };
    return candidate.code === AUTH_REQUIRED_CODE || candidate.code === SESSION_EXPIRED_CODE;
}

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();

type TokenResponse = {
    accessToken: string;
    refreshToken?: string;
};

export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

export type QueryValue = string | number | boolean | null | undefined | Array<string | number | boolean>;

export interface RequestOptions<TBody = unknown> {
    params?: Record<string, QueryValue>;
    headers?: Record<string, string>;
    body?: TBody;
    timeoutMs?: number;
    credentials?: RequestCredentials;
    auth?: boolean;
}

const DEFAULT_HEADERS: Record<string, string> = {
    Accept: "application/json",
};

// 발음/회화 분석 호출이 G2P + ASR + GOP + 매처 + 메시지 생성을 거쳐 평균 5~15s.
// 10s 였을 때 placement 4 번째 분석 등에서 "요청 시간이 초과되었습니다" 가 학습자에게 노출됨.
// 30s 로 늘려 일반적 분석 응답 안에 들어오게 함. 빠른 API (getMyInfo 등) 는 성공 시 timeout 미도달 → 사용자 체감 변화 없음.
const DEFAULT_TIMEOUT_MS = 30000;

function isFormData(value: unknown): value is FormData {
    return typeof FormData !== "undefined" && value instanceof FormData;
}

function buildQueryString(params?: Record<string, QueryValue>): string {
    if (!params) return "";

    const searchParams = new URLSearchParams();

    Object.entries(params).forEach(([key, value]) => {
        if (value === null || value === undefined) return;

        if (Array.isArray(value)) {
            value.forEach((item) => searchParams.append(key, String(item)));
            return;
        }

        searchParams.append(key, String(value));
    });

    const qs = searchParams.toString();
    return qs ? `?${qs}` : "";
}

function buildUrl(path: string, params?: Record<string, QueryValue>): string {
    if (!API_BASE_URL) {
        throw new Error("NEXT_PUBLIC_API_BASE_URL이 설정되지 않았습니다.");
    }

    const base = API_BASE_URL.replace(/\/+$/, "");
    const normalizedPath = path.replace(/^\/+/, "");
    return `${base}/${normalizedPath}${buildQueryString(params)}`;
}

async function parseBody(res: Response): Promise<unknown> {
    const contentType = res.headers.get("content-type") ?? "";

    if (contentType.includes("application/json")) {
        try {
            return await res.json();
        } catch {
            return null;
        }
    }

    try {
        return await res.text();
    } catch {
        return null;
    }
}

function normalizeError(status: number, data: ApiErrorPayload | null): NormalizedApiError {
    return {
        status,
        code: data?.code ?? null,
        message: data?.message ?? "요청 처리 중 오류가 발생했습니다.",
        details: data ?? null,
    };
}

function isNormalizedApiError(error: unknown): error is NormalizedApiError {
    return typeof error === "object" && error !== null && typeof (error as { status?: unknown }).status === "number" && typeof (error as { message?: unknown }).message === "string";
}

function toApiErrorPayload(value: unknown): ApiErrorPayload | null {
    if (typeof value !== "object" || value === null) return null;

    const candidate = value as Partial<ApiErrorPayload>;
    if (typeof candidate.code !== "string" || typeof candidate.message !== "string") return null;

    return {
        isSuccess: false,
        code: candidate.code,
        message: candidate.message,
    };
}

async function fetchWithTimeout(url: string, init: RequestInit, timeoutMs: number) {
    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

    try {
        const response = await fetch(url, {
            ...init,
            signal: controller.signal,
            cache: "no-store",
        });

        const data = await parseBody(response);
        return { response, data };
    } finally {
        clearTimeout(timeoutId);
    }
}

let refreshRequestPromise: Promise<string> | null = null;

async function refreshAccessToken(timeoutMs: number): Promise<string> {
    const refreshToken = getRefreshToken();

    if (!refreshToken) {
        // Track-P — access token 은 있으나 refresh token 이 사라진 변종 케이스.
        // 만료/잘못된 storage 조작 등으로 발생. 사용자 입장에서는 "세션이
        // 만료된" 상태와 동일하게 처리하는 것이 가장 자연스럽다.
        clearAuthTokens();
        dispatchAuthRequired("expired");
        throw {
            status: 401,
            code: SESSION_EXPIRED_CODE,
            message: SESSION_EXPIRED_MESSAGE,
            details: null,
        } satisfies NormalizedApiError;
    }

    if (!refreshRequestPromise) {
        refreshRequestPromise = (async () => {
            try {
                const { response, data } = await fetchWithTimeout(
                    buildUrl(USER_ENDPOINTS.refresh),
                    {
                        method: "POST",
                        headers: {
                            ...DEFAULT_HEADERS,
                            Authorization: `Bearer ${refreshToken}`,
                        },
                        credentials: "include",
                    },
                    timeoutMs,
                );

                if (!response.ok) {
                    // refresh 실패 — 토큰 invalidate + 글로벌 만료 이벤트 + 사용자
                    // 친화 메시지로 정규화 (BE 의 "유효하지 않은 토큰입니다" 같은
                    // 메시지는 학습자에게 노출하지 않는다).
                    clearAuthTokens();
                    dispatchAuthRequired("expired");
                    throw {
                        status: response.status,
                        code: SESSION_EXPIRED_CODE,
                        message: SESSION_EXPIRED_MESSAGE,
                        details: data ?? null,
                    } satisfies NormalizedApiError;
                }

                const result = (data as ApiResponse<TokenResponse>).result;
                setAuthTokens(result);
                return result.accessToken;
            } catch (error: unknown) {
                if (error instanceof DOMException && error.name === "AbortError") {
                    throw {
                        status: 0,
                        code: "TIMEOUT",
                        message: "요청 시간이 초과되었습니다.",
                        details: null,
                    } satisfies NormalizedApiError;
                }

                if (isNormalizedApiError(error)) {
                    throw error;
                }

                clearAuthTokens();
                dispatchAuthRequired("expired");
                throw {
                    status: 0,
                    code: "NETWORK_ERROR",
                    message: "네트워크 오류가 발생했습니다.",
                    details: error,
                } satisfies NormalizedApiError;
            } finally {
                refreshRequestPromise = null;
            }
        })();
    }

    return refreshRequestPromise;
}

export async function request<TResponse, TBody = unknown>(method: HttpMethod, path: string, options: RequestOptions<TBody> = {}): Promise<TResponse> {
    const { params, headers = {}, body, timeoutMs = DEFAULT_TIMEOUT_MS, credentials = "omit", auth = true } = options;

    const finalHeaders: Record<string, string> = { ...DEFAULT_HEADERS, ...headers };

    if (body !== undefined && !isFormData(body) && !finalHeaders["Content-Type"]) {
        finalHeaders["Content-Type"] = "application/json";
    }

    if (auth) {
        const token = getAccessToken();
        if (token) {
            finalHeaders.Authorization = `Bearer ${token}`;
        } else {
            // Track-P — 비로그인 사용자가 보호된 API 를 호출한 경우.
            //
            // 이전에는 토큰 없이 그대로 BE 로 보내고 401 → refresh 시도 → "리프레시
            // 토큰이 없습니다" 메시지가 사용자에게 노출됐다. 이제는 BE 에 보내지
            // 않고 client 단에서 즉시 throw + 글로벌 auth-required 이벤트로
            // 로그인 dialog 를 띄운다.
            //
            // refresh 엔드포인트 자체는 access token 이 없어도 호출 가능해야 하므로
            // (refresh token 만 가지고 호출), 해당 path 는 예외 처리한다.
            if (path !== USER_ENDPOINTS.refresh) {
                dispatchAuthRequired("missing");
                const authErr: NormalizedApiError = {
                    status: 401,
                    code: AUTH_REQUIRED_CODE,
                    message: AUTH_REQUIRED_MESSAGE,
                    details: null,
                };
                reportInfo("auth required (no token)", { context: "api-client", method, path });
                throw authErr;
            }
        }
    }

    const requestUrl = buildUrl(path, params);
    const requestBody = body === undefined ? undefined : isFormData(body) ? body : JSON.stringify(body);

    try {
        let { response, data } = await fetchWithTimeout(
            requestUrl,
            {
                method,
                headers: finalHeaders,
                body: requestBody,
                credentials,
            },
            timeoutMs,
        );

        if (response.status === 401 && auth && path !== USER_ENDPOINTS.refresh) {
            reportInfo("token refresh started", { context: "api-client", method, path });

            const newAccessToken = await refreshAccessToken(timeoutMs);
            finalHeaders.Authorization = `Bearer ${newAccessToken}`;

            reportInfo("token refresh completed", { context: "api-client", method, path });

            ({ response, data } = await fetchWithTimeout(
                requestUrl,
                {
                    method,
                    headers: finalHeaders,
                    body: requestBody,
                    credentials,
                },
                timeoutMs,
            ));
        }

        if (!response.ok) {
            const requestId = response.headers.get("X-Request-Id") ?? undefined;
            let err = normalizeError(response.status, toApiErrorPayload(data));

            // Track-P — BE 의 인증 관련 raw 메시지 ("인증이 필요합니다." /
            // "유효하지 않은 토큰입니다." 등) 가 학습자에게 그대로 노출되지
            // 않도록 client 단에서 친화 메시지로 정규화한다. refresh 후에도
            // 401 이 다시 나는 케이스는 세션 만료로 간주.
            if (response.status === 401 && auth) {
                clearAuthTokens();
                dispatchAuthRequired("expired");
                err = {
                    status: 401,
                    code: SESSION_EXPIRED_CODE,
                    message: SESSION_EXPIRED_MESSAGE,
                    details: err.details,
                };
            }

            reportError(err, {
                context: "api-client",
                method,
                path,
                status: err.status,
                code: err.code ?? undefined,
                requestId,
            });
            throw err;
        }

        return data as TResponse;
    } catch (error: unknown) {
        if (error instanceof DOMException && error.name === "AbortError") {
            const timeoutErr: NormalizedApiError = {
                status: 0,
                code: "TIMEOUT",
                message: "요청 시간이 초과되었습니다.",
                details: null,
            };
            reportError(timeoutErr, { context: "api-client", method, path, code: "TIMEOUT" });
            throw timeoutErr;
        }

        if (isNormalizedApiError(error)) {
            // already reported at throw site above; re-throw as-is
            throw error;
        }

        const networkErr: NormalizedApiError = {
            status: 0,
            code: "NETWORK_ERROR",
            message: "네트워크 오류가 발생했습니다.",
            details: error,
        };
        reportError(networkErr, { context: "api-client", method, path, code: "NETWORK_ERROR" });
        throw networkErr;
    }
}

export const api = {
    get: <TResponse>(path: string, options?: Omit<RequestOptions, "body">) => request<TResponse>("GET", path, options),

    post: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("POST", path, { ...options, body }),

    put: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("PUT", path, { ...options, body }),

    patch: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("PATCH", path, { ...options, body }),

    delete: <TResponse>(path: string, options?: Omit<RequestOptions, "body">) => request<TResponse>("DELETE", path, options),
};
