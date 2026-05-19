"use client";

import { useEffect, useState } from "react";

import { getPlacementStatus } from "@/features/placement/api/placement-api";
import { AUTH_CHANGE_EVENT, getAccessToken } from "@/lib/auth/token-store";
import type { PlacementWeakSignature } from "@/features/placement/types/placement";

/**
 * 로그인된 사용자의 placement 약점 시그니처를 구독하는 hook.
 *
 * placement 완료 → ``PlacementWeakSignature[]`` 반환.
 * 미완료 / 비로그인 / 오류 → ``null`` 반환 (호출 측은 null을 "약점 가중치 없음"으로 처리).
 *
 * - GET /api/v1/users/placement 를 페이지 마운트 시 1회만 호출한다.
 * - AUTH_CHANGE_EVENT / storage 이벤트에 반응해 로그인 상태가 바뀌면 재조회한다.
 */
export function usePlacementWeakness(): PlacementWeakSignature[] | null {
    const [weakSignatures, setWeakSignatures] = useState<PlacementWeakSignature[] | null>(null);

    useEffect(() => {
        let cancelled = false;

        const sync = async () => {
            const accessToken = getAccessToken();
            if (!accessToken) {
                if (!cancelled) setWeakSignatures(null);
                return;
            }

            try {
                const status = await getPlacementStatus();
                if (cancelled) return;
                if (status.placementCompleted && status.weakSignatures && status.weakSignatures.length > 0) {
                    setWeakSignatures(status.weakSignatures);
                } else {
                    setWeakSignatures(null);
                }
            } catch {
                if (!cancelled) setWeakSignatures(null);
            }
        };

        void sync();

        const handleAuthChange = () => {
            setWeakSignatures(null);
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

    return weakSignatures;
}
