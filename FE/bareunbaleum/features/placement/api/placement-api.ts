/**
 * P3.15 — placement test API.
 *
 * BE 엔드포인트:
 *   - POST /api/v1/users/placement — 결과 제출 + User 갱신
 *   - GET  /api/v1/users/placement — 현재 상태 조회 (placementCompleted + 결과)
 *
 * 응답 wrapper(``ApiResponse``)는 BE 가 자동으로 감싸므로 풀어서 결과만 노출.
 */

import { api } from "@/lib/api/client";
import { API_PREFIX } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type {
    PlacementAttempt,
    PlacementResult,
    PlacementStatus,
} from "@/features/placement/types/placement";

const PLACEMENT_ENDPOINT = `${API_PREFIX}/users/placement`;

export interface PlacementSubmitBody {
    attempts: PlacementAttempt[];
}

/**
 * 진단 결과 제출. BE 가 즉시 산출/저장하고 ``PlacementResult`` 를 응답한다.
 */
export async function submitPlacement(body: PlacementSubmitBody): Promise<PlacementResult> {
    const response = await api.post<ApiResponse<PlacementResult>, PlacementSubmitBody>(
        PLACEMENT_ENDPOINT,
        body,
    );
    if (!response.result) {
        throw new Error("진단 결과 응답이 비어 있습니다.");
    }
    return response.result;
}

/**
 * 진단 상태 조회. 미완료 사용자도 200 + placementCompleted=false 응답.
 * 401 등 인증 실패는 호출 측이 catch 해서 비로그인 분기로 처리해야 한다.
 */
export async function getPlacementStatus(): Promise<PlacementStatus> {
    const response = await api.get<ApiResponse<PlacementStatus>>(PLACEMENT_ENDPOINT);
    if (!response.result) {
        // BE 는 항상 채워서 보냄. 방어 차원으로 빈 객체 반환.
        return { placementCompleted: false };
    }
    return response.result;
}
