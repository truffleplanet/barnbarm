"use client";

import { useEffect, useState } from "react";

import { loadProfile, peekCachedProfile, resetProfileCache } from "@/features/auth/utils/profile-cache";
import { AUTH_CHANGE_EVENT, getAccessToken } from "@/lib/auth/token-store";
import { mapNationalCodeToL1 } from "@/features/recommendation/utils/l1-mapping";
import type { LearnerL1 } from "@/features/recommendation/data/sentences";

/**
 * 로그인된 사용자의 ``nationalCode`` → ``LearnerL1`` 매핑을 구독하는 hook.
 *
 * 헤더의 동일한 ``profile-cache`` 모듈을 재사용하므로 ``/me`` API 호출은
 * 헤더와 합쳐 페이지당 1회만 발생한다 (in-flight Promise 공유).
 *
 * 인증 토큰이 없거나, 응답에 ``nationalCode`` 가 없거나, 매핑 불가능한 값이면
 * ``null``을 반환한다. 컴포넌트는 ``null``을 "비로그인과 동일한 일반 추천만 노출"
 * 신호로 해석한다.
 */
export function useLearnerL1(): LearnerL1 | null {
    // 초기 SSR/CSR 일관성을 위해 캐시 스냅샷이 있으면 즉시 사용한다.
    // (캐시가 비어있다면 ``null``로 시작 → useEffect에서 채워짐)
    const [l1, setL1] = useState<LearnerL1 | null>(() => {
        if (typeof window === "undefined") return null;
        const cached = peekCachedProfile();
        return cached ? mapNationalCodeToL1(cached.nationalCode) : null;
    });

    useEffect(() => {
        let cancelled = false;

        const sync = async () => {
            const accessToken = getAccessToken();
            if (!accessToken) {
                resetProfileCache();
                if (!cancelled) setL1(null);
                return;
            }

            const profile = await loadProfile(accessToken);
            if (cancelled) return;
            setL1(profile ? mapNationalCodeToL1(profile.nationalCode) : null);
        };

        void sync();

        const handleAuthChange = () => {
            resetProfileCache();
            void sync();
        };

        window.addEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
        window.addEventListener("storage", handleAuthChange);

        return () => {
            cancelled = true;
            window.removeEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
            window.removeEventListener("storage", handleAuthChange);
        };
    }, []);

    return l1;
}
