"use client";

import { getMyInfo } from "@/features/auth/api/me-api";

/**
 * 로그인된 사용자 프로필의 모듈-레벨 캐시.
 *
 * 헤더(``components/shared/header.tsx``)와 추천 패널 같은 다른 위젯이 동일한
 * ``/me`` 응답을 중복으로 호출하지 않도록 공유한다.
 *
 * 캐시는 ``accessToken`` 단위로 무효화되며 (토큰이 바뀌면 자동으로 다시 받기),
 * 외부에서 명시적으로 ``resetProfileCache()``를 부르면 즉시 비워진다.
 * 동시에 여러 위젯이 시작 시점에 요청을 보낼 때 in-flight Promise를 공유한다.
 */
export interface CachedProfile {
    nickname: string;
    /** ``attendanceStreak`` from BE. ``null`` when the API didn't surface it. */
    attendanceStreak: number | null;
    /**
     * ``nationalCode`` from BE (예: "베트남" / "VIETNAM"). 누락 / 비로그인 시 ``null``.
     * P2.10 추천 패널이 ``mapNationalCodeToL1``으로 변환해 사용한다.
     */
    nationalCode: string | null;
    /**
     * P3.15 — 맞춤 진단 완료 여부. ``false`` 이면 header guard가 onboarding dialog를 표시한다.
     * BE 응답에서 필드 누락 시(레거시) ``true`` 로 간주 — 기존 사용자를 과도하게 방해하지 않는다.
     */
    placementCompleted: boolean;
}

let cachedAccessToken: string | null = null;
let cachedProfile: CachedProfile | null = null;
let profileRequest: Promise<CachedProfile | null> | null = null;

/**
 * 캐시된 프로필을 반환하거나, 캐시가 비어있으면 ``getMyInfo``를 호출해 갱신한다.
 *
 * @param accessToken 현재 액세스 토큰. 토큰이 캐시된 것과 다르면 캐시 무효화.
 * @returns 캐시 또는 새로 받은 프로필. 요청이 실패하면 ``null``.
 */
export async function loadProfile(accessToken: string): Promise<CachedProfile | null> {
    if (cachedAccessToken === accessToken && cachedProfile) {
        return cachedProfile;
    }

    if (profileRequest) {
        return profileRequest;
    }

    profileRequest = (async () => {
        try {
            const response = await getMyInfo();
            const result = response.result;
            const streakRaw = (result as { attendanceStreak?: number }).attendanceStreak;
            const nationalCodeRaw = (result as { nationalCode?: string | null }).nationalCode;
            // P3.15 — placementCompleted 누락(레거시) 시 true 로 간주해 기존 사용자 방해 방지.
            const placementCompletedRaw = (result as { placementCompleted?: boolean }).placementCompleted;
            const next: CachedProfile = {
                nickname: result.nickname,
                attendanceStreak: typeof streakRaw === "number" && Number.isFinite(streakRaw) ? streakRaw : null,
                nationalCode: typeof nationalCodeRaw === "string" && nationalCodeRaw.length > 0 ? nationalCodeRaw : null,
                placementCompleted: typeof placementCompletedRaw === "boolean" ? placementCompletedRaw : true,
            };

            cachedAccessToken = accessToken;
            cachedProfile = next;

            return next;
        } catch {
            cachedAccessToken = null;
            cachedProfile = null;
            return null;
        } finally {
            profileRequest = null;
        }
    })();

    return profileRequest;
}

/**
 * 캐시 즉시 무효화. 로그아웃 / 토큰 변경 / 회원 정보 수정 후 호출.
 */
export function resetProfileCache(): void {
    cachedAccessToken = null;
    cachedProfile = null;
    profileRequest = null;
}

/**
 * 현재 캐시된 프로필 스냅샷(또는 ``null``)을 동기로 반환한다.
 * 캐시가 비어있을 때는 ``loadProfile``을 호출하지 않는다 — 부수 효과 없는 lookup용.
 */
export function peekCachedProfile(): CachedProfile | null {
    return cachedProfile;
}
