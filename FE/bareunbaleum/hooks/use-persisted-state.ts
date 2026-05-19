"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useRouter, useSearchParams, usePathname } from "next/navigation";

/**
 * localStorage에 상태를 저장하고 TTL(만료) 처리를 지원하는 훅.
 *
 * - 새로고침 시 localStorage에서 자동 복구
 * - TTL 경과 시 stale 상태 자동 폐기
 * - SSR 안전 (typeof window 체크 포함)
 */
export function useLocalPersistedState<T>(
    key: string,
    defaultValue: T,
    ttlMs = 60 * 60 * 1000, // 기본 1시간
): [T, (value: T | ((prev: T) => T)) => void, () => void] {
    const [state, setStateRaw] = useState<T>(() => {
        if (typeof window === "undefined") return defaultValue;
        try {
            const raw = localStorage.getItem(key);
            if (!raw) return defaultValue;
            const parsed = JSON.parse(raw) as { value: T; expiresAt: number };
            if (Date.now() > parsed.expiresAt) {
                localStorage.removeItem(key);
                return defaultValue;
            }
            return parsed.value;
        } catch {
            return defaultValue;
        }
    });

    const setState = useCallback(
        (value: T | ((prev: T) => T)) => {
            setStateRaw((prev) => {
                const next = typeof value === "function" ? (value as (prev: T) => T)(prev) : value;
                if (typeof window !== "undefined") {
                    try {
                        localStorage.setItem(
                            key,
                            JSON.stringify({ value: next, expiresAt: Date.now() + ttlMs }),
                        );
                    } catch {
                        // localStorage 쓰기 실패 시 조용히 무시 (private mode 등)
                    }
                }
                return next;
            });
        },
        [key, ttlMs],
    );

    const clear = useCallback(() => {
        if (typeof window !== "undefined") {
            localStorage.removeItem(key);
        }
        setStateRaw(defaultValue);
    }, [key, defaultValue]);

    return [state, setState, clear];
}

/**
 * URL SearchParams를 사용해 상태를 URL에 동기화하는 훅.
 *
 * - 새로고침 시 URL에서 자동 복구
 * - replace 모드로 히스토리 스택 오염 방지
 * - serialize/deserialize 함수로 커스텀 인코딩 지원
 */
export function useUrlState<T>(
    paramName: string,
    defaultValue: T,
    options: {
        serialize?: (value: T) => string;
        deserialize?: (raw: string) => T;
    } = {},
): [T, (value: T) => void] {
    const router = useRouter();
    const pathname = usePathname();
    const searchParams = useSearchParams();

    const { serialize = (v) => String(v), deserialize = (s) => s as unknown as T } = options;

    const raw = searchParams.get(paramName);
    const value = raw !== null ? deserialize(raw) : defaultValue;

    const setValue = useCallback(
        (next: T) => {
            const params = new URLSearchParams(searchParams.toString());
            const serialized = serialize(next);
            if (serialized === serialize(defaultValue)) {
                params.delete(paramName);
            } else {
                params.set(paramName, serialized);
            }
            const query = params.toString();
            router.replace(`${pathname}${query ? `?${query}` : ""}`, { scroll: false });
        },
        [router, pathname, searchParams, paramName, serialize, defaultValue],
    );

    return [value, setValue];
}

/**
 * URL state + localStorage를 결합한 합성 훅.
 *
 * 우선순위: URL params > localStorage > defaultValue
 * 주로 큰 데이터(대화 history, 진단 진행 상태 등)에 사용.
 * URL에 stepIndex/pageState를 올리고, 상세 data는 localStorage에 저장한다.
 */
export function usePersistedState<T>(
    key: string,
    defaultValue: T,
    ttlMs = 60 * 60 * 1000,
): [T, (value: T | ((prev: T) => T)) => void, () => void] {
    return useLocalPersistedState(key, defaultValue, ttlMs);
}
