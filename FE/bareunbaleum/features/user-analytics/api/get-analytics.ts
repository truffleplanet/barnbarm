import { api } from "@/lib/api/client";
import { USER_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type { UserAnalyticsResult } from "@/features/user-analytics/types/analytics";

/**
 * P2.9 — 학습 분석 마이페이지 데이터를 한 번의 호출로 가져온다.
 * 응답 wrapper(``ApiResponse``)를 풀어 ``result`` 만 돌려준다.
 */
export async function getUserAnalytics(): Promise<UserAnalyticsResult> {
    const response = await api.get<ApiResponse<UserAnalyticsResult>>(USER_ENDPOINTS.analytics);
    return response.result;
}
