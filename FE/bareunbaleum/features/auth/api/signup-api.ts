import { api } from '@/lib/api/client';
import { USER_ENDPOINTS } from '@/lib/api/endpoints';
import type { SignupRequest } from '@/features/auth/types/signup-result';

export async function signUp(body: SignupRequest) {
    return api.post<void, SignupRequest>(USER_ENDPOINTS.signup, body, {
        auth: false,
    })
}
