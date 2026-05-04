import type { MyInfoResult } from "@/features/auth/types/my-info-result";
import { api } from "@/lib/api/client";
import { USER_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";

export async function getMyInfo() {
    return api.get<ApiResponse<MyInfoResult>>(USER_ENDPOINTS.me);
}
