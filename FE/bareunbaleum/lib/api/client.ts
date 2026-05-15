import { USER_ENDPOINTS } from "./endpoints";
import type { ApiErrorPayload, ApiResponse, NormalizedApiError } from "./types";
import { clearAuthTokens, getAccessToken, getRefreshToken, setAuthTokens } from "@/lib/auth/token-store";
import { reportError, reportInfo } from "@/lib/reporter";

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

const DEFAULT_TIMEOUT_MS = 10000;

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
        clearAuthTokens();
        throw {
            status: 401,
            code: "REFRESH_TOKEN_MISSING",
            message: "리프레시 토큰이 없습니다.",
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
                    clearAuthTokens();
                    throw normalizeError(response.status, toApiErrorPayload(data));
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
            const err = normalizeError(response.status, toApiErrorPayload(data));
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
