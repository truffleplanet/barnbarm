import type { ApiErrorPayload, NormalizedApiError } from "./types";

const API_BASE_URL = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();

// 오타 방지를 위한 HTTP 메서드 타입 제한
export type HttpMethod = "GET" | "POST" | "PUT" | "PATCH" | "DELETE";

// 쿼리 파라미터 허용 값 타입
export type QueryValue = string | number | boolean | null | undefined | Array<string | number | boolean>;

// request() 1회 호출 옵션 타입
export interface RequestOptions<TBody = unknown> {
    params?: Record<string, QueryValue>;
    headers?: Record<string, string>;
    body?: TBody;
    timeoutMs?: number;
    credentials?: RequestCredentials;
    auth?: boolean; // true면 Authorization 헤더 자동 추가
}

// JSON API 기본 헤더
const DEFAULT_HEADERS: Record<string, string> = {
    Accept: "application/json",
};

// 요청별 timeoutMs 미지정 시 기본 타임아웃(ms)
const DEFAULT_TIMEOUT_MS = 10000;

// 액세스 토큰 조회 단일 지점
// 토큰 저장 위치 변경 시 이 함수만 수정
function getAccessToken(): string | null {
    if (typeof window === "undefined") return null;
    return localStorage.getItem("accessToken");
}

// FormData 전송 시 브라우저의 Content-Type 자동 설정 사용
function isFormData(value: unknown): value is FormData {
    return typeof FormData !== "undefined" && value instanceof FormData;
}

// params 객체 -> 쿼리 문자열 변환. 예: { page: 1 } -> ?page=1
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

// 최종 URL 생성: base URL + path + query string
function buildUrl(path: string, params?: Record<string, QueryValue>): string {
    if (!API_BASE_URL) {
        throw new Error("NEXT_PUBLIC_API_BASE_URL이 설정되지 않았습니다.");
    }

    const base = API_BASE_URL.replace(/\/+$/, "");
    const normalizedPath = path.replace(/^\/+/, "");
    return `${base}/${normalizedPath}${buildQueryString(params)}`;
}

// 응답 본문 안전 파싱(JSON/텍스트)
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

// 백엔드 에러 응답 정규화
function normalizeError(status: number, data: ApiErrorPayload | null): NormalizedApiError {
    return {
        status,
        code: data?.code ?? null,
        message: data?.message ?? "요청 처리 중 오류가 발생했습니다.",
        details: data ?? null,
    };
}

function isNormalizedApiError(error: unknown): error is NormalizedApiError {
    return (
        typeof error === "object" &&
        error !== null &&
        typeof (error as { status?: unknown }).status === "number" &&
        typeof (error as { message?: unknown }).message === "string"
    );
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

// 메서드 래퍼(get/post/...)의 공통 요청 엔진
export async function request<TResponse, TBody = unknown>(method: HttpMethod, path: string, options: RequestOptions<TBody> = {}): Promise<TResponse> {
    const { params, headers = {}, body, timeoutMs = DEFAULT_TIMEOUT_MS, credentials = "omit", auth = true } = options;

    // 기본 헤더 + 요청별 헤더 병합
    const finalHeaders: Record<string, string> = { ...DEFAULT_HEADERS, ...headers };

    // JSON body 전송 시에만 Content-Type 설정
    if (body !== undefined && !isFormData(body) && !finalHeaders["Content-Type"]) {
        finalHeaders["Content-Type"] = "application/json";
    }

    // auth=true일 때 액세스 토큰 Authorization 헤더 추가
    if (auth) {
        const token = getAccessToken();
        if (token) {
            finalHeaders.Authorization = `Bearer ${token}`;
        }
    }

    const controller = new AbortController();
    const timeoutId = setTimeout(() => controller.abort(), timeoutMs);

    try {
        // 실제 HTTP 요청 실행
        const response = await fetch(buildUrl(path, params), {
            method,
            headers: finalHeaders,
            body: body === undefined ? undefined : isFormData(body) ? body : JSON.stringify(body),
            signal: controller.signal,
            credentials,
            cache: "no-store",
        });

        // 응답 본문 1회 파싱 후 성공/실패 공통 사용
        const data = await parseBody(response);

        if (!response.ok) {
            throw normalizeError(response.status, toApiErrorPayload(data));
        }

        return data as TResponse;
    } catch (error: unknown) {
        // AbortController 중단 케이스(타임아웃)
        if (error instanceof DOMException && error.name === "AbortError") {
            throw {
                status: 0,
                code: "TIMEOUT",
                message: "요청 시간이 초과되었습니다.",
                details: null,
            } satisfies NormalizedApiError;
        }

        // 이미 정규화된 에러면 그대로 throw
        if (isNormalizedApiError(error)) {
            throw error;
        }

        // 그 외 예외는 네트워크 에러로 처리
        throw {
            status: 0,
            code: "NETWORK_ERROR",
            message: "네트워크 오류가 발생했습니다.",
            details: error,
        } satisfies NormalizedApiError;
    } finally {
        clearTimeout(timeoutId);
    }
}

// 메서드별 헬퍼
export const api = {
    get: <TResponse>(path: string, options?: Omit<RequestOptions, "body">) => request<TResponse>("GET", path, options),

    post: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("POST", path, { ...options, body }),

    put: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("PUT", path, { ...options, body }),

    patch: <TResponse, TBody = unknown>(path: string, body?: TBody, options?: Omit<RequestOptions<TBody>, "body">) => request<TResponse, TBody>("PATCH", path, { ...options, body }),

    delete: <TResponse>(path: string, options?: Omit<RequestOptions, "body">) => request<TResponse>("DELETE", path, options),
};
