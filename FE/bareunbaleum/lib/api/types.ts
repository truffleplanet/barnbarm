// 서버 성공 응답 공통 형태 
export interface ApiResponse<T> {
    isSuccess: boolean;
    message: string;
    result: T;
}

// 서버 에러 응답 원본 형태 
export interface ApiErrorPayload {
    isSuccess: false;
    code: string;
    message: string;
}

// 프론트에서 통일해서 쓰는 에러 
export interface NormalizedApiError {
    status: number;
    code: string | null;
    message: string;
    details: unknown;
}