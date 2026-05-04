import { api } from "@/lib/api/client";
import { USER_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type { LoginRequest, LoginResponse } from "@/features/auth/types/login-result";

export async function login(body: LoginRequest) {
    return api.post<ApiResponse<LoginResponse>, LoginRequest>(USER_ENDPOINTS.login, body, {
        auth: false,
    });
}
