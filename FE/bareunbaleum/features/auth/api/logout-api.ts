import { api } from "@/lib/api/client";
import { USER_ENDPOINTS } from "@/lib/api/endpoints";

export async function logout() {
    return api.post<void>(USER_ENDPOINTS.logout);
}
