/**
 * 글로벌 에러 reporter (LS5)
 *
 * - dev: console.error/warn/info에 JSON 한 줄 출력
 * - prod: navigator.sendBeacon / fetch keepalive로 NEXT_PUBLIC_LOG_ENDPOINT 발사 (없으면 noop)
 *         Sentry 통합 hook interface 준비 (실 통합은 후속 작업)
 *
 * 성능 원칙:
 * - 모든 prod 전송은 비동기 fire-and-forget. 실패해도 앱 동작에 영향 없음.
 * - PII / audio bytes / user input 텍스트 절대 포함 금지.
 * - 필드명은 logging-contracts.md §2 §3 규약 준수 (camelCase).
 */

export type LogContext = {
    /** 호출 위치 식별자 */
    context: string;
    /** HTTP correlation ID (응답 헤더 X-Request-Id) */
    requestId?: string;
    /** 비동기 작업 ID */
    jobId?: string;
    /** HTTP 상태 코드 */
    status?: number;
    /** 애플리케이션 에러 코드 */
    code?: string;
    /** 추가 평면 필드 (depth 1, 스칼라만) */
    [k: string]: unknown;
};

type LogLevel = "error" | "warn" | "info";

// ─── Sentry hook interface (실 통합은 후속) ────────────────────────────────────

interface SentryLike {
    captureException(error: unknown, hint?: { extra?: Record<string, unknown> }): void;
    captureMessage(msg: string, level?: "warning" | "info"): void;
}

function getSentry(): SentryLike | null {
    if (typeof window === "undefined") return null;
    // eslint-disable-next-line @typescript-eslint/no-explicit-any
    const g = window as any;
    // window.Sentry가 주입되어 있으면 사용, 없으면 noop
    if (g.Sentry && typeof g.Sentry.captureException === "function") {
        return g.Sentry as SentryLike;
    }
    return null;
}

// ─── 내부 직렬화 ──────────────────────────────────────────────────────────────

function serializeError(error: unknown): Record<string, unknown> {
    if (error instanceof Error) {
        return {
            errorName: error.name,
            errorMessage: error.message,
            // stack은 prod 로그에만 포함 (dev는 console에서 직접 확인 가능)
            ...(process.env.NODE_ENV === "production" ? { stack: error.stack } : {}),
        };
    }
    if (typeof error === "string") {
        return { errorMessage: error };
    }
    if (typeof error === "object" && error !== null) {
        const e = error as Record<string, unknown>;
        return {
            ...(typeof e.message === "string" ? { errorMessage: e.message } : {}),
            ...(typeof e.code === "string" ? { errorCode: e.code } : {}),
            ...(typeof e.status === "number" ? { errorStatus: e.status } : {}),
        };
    }
    return {};
}

function buildPayload(level: LogLevel, msg: string, ctx: LogContext, errorFields?: Record<string, unknown>) {
    const { context, requestId, jobId, ...rest } = ctx;
    return {
        timestamp: new Date().toISOString(),
        level: level.toUpperCase(),
        logger: "fe.reporter",
        msg,
        context,
        ...(requestId ? { requestId } : {}),
        ...(jobId ? { jobId } : {}),
        ...rest,
        ...(errorFields ?? {}),
    };
}

// ─── prod 전송 ────────────────────────────────────────────────────────────────

const LOG_ENDPOINT = process.env.NEXT_PUBLIC_LOG_ENDPOINT;

function sendToEndpoint(payload: Record<string, unknown>): void {
    if (!LOG_ENDPOINT) return;

    const body = JSON.stringify(payload);

    // sendBeacon 우선 (페이지 언로드 시에도 전송 보장)
    if (typeof navigator !== "undefined" && typeof navigator.sendBeacon === "function") {
        try {
            navigator.sendBeacon(LOG_ENDPOINT, new Blob([body], { type: "application/json" }));
            return;
        } catch {
            // fall through to fetch
        }
    }

    // fallback: fetch keepalive (fire-and-forget)
    try {
        void fetch(LOG_ENDPOINT, {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body,
            keepalive: true,
        });
    } catch {
        // 전송 실패해도 앱 동작에 영향 없음
    }
}

// ─── 핵심 emit ────────────────────────────────────────────────────────────────

function emit(level: LogLevel, msg: string, ctx: LogContext, errorFields?: Record<string, unknown>): void {
    const payload = buildPayload(level, msg, ctx, errorFields);

    if (process.env.NODE_ENV !== "production") {
        // dev: 가독성 있는 JSON 한 줄 출력
        if (level === "error") {
            console.error(JSON.stringify(payload));
        } else if (level === "warn") {
            console.warn(JSON.stringify(payload));
        } else {
            console.info(JSON.stringify(payload));
        }
        return;
    }

    // prod: 비동기 fire-and-forget
    sendToEndpoint(payload);
}

// ─── 공개 API ─────────────────────────────────────────────────────────────────

/**
 * 에러 reporter. catch(err)에서 호출.
 * PII / audio bytes / user input 텍스트 절대 포함 금지.
 */
export function reportError(error: unknown, ctx: LogContext): void {
    const errorFields = serializeError(error);
    const msg = typeof errorFields.errorMessage === "string" ? errorFields.errorMessage : "unhandled error";
    emit("error", msg, ctx, errorFields);

    // Sentry hook (있을 때만)
    if (process.env.NODE_ENV === "production") {
        getSentry()?.captureException(error, {
            extra: { context: ctx.context, requestId: ctx.requestId, jobId: ctx.jobId },
        });
    }
}

/** fatal = reportError alias (Error Boundary용) */
export const reportFatal = reportError;

/**
 * 경고 reporter. fallback 발사, 필드 누락 등 자동 복구 가능 케이스.
 */
export function reportWarning(msg: string, ctx: LogContext): void {
    emit("warn", msg, ctx);

    if (process.env.NODE_ENV === "production") {
        getSentry()?.captureMessage(msg, "warning");
    }
}

/**
 * 정보 reporter. 상태 전이, 재시도 시작/완료 등.
 */
export function reportInfo(msg: string, ctx: LogContext): void {
    emit("info", msg, ctx);
}
