// API 공통 prefix
export const API_PREFIX = "/api/v1" as const;

// prefix + path 결합 헬퍼
const v1 = (path: string) => `${API_PREFIX}${path}`;

// 사용자(인증 포함) 관련 엔드포인트
export const USER_ENDPOINTS = {
    // auth
    signup: v1("/auth/signup"),
    login: v1("/auth/login"),
    refresh: v1("/auth/refresh"),
    logout: v1("/auth/logout"),
    inactive: v1("/auth/inactive"),

    // users
    me: v1("/users"), // GET(조회), PATCH(수정)
    attendances: v1("/users/attendances"),
    images: v1("/users/images"),
    analytics: v1("/users/analytics"),
} as const;

// 스피치 관련 엔드포인트
export const SPEECH_ENDPOINTS = {
    scripts: v1("/speech/scripts"),
    analyze: v1("/speech"),
    audio: v1("/speech/audio"),
    records: v1("/speech/records"),
    bookmarks: v1("/speech/bookmarks"),
} as const;

// 연습 관련 엔드포인트
export const PRACTICE_ENDPOINTS = {
    pronunciation: v1("/pronunciations"),
    pronunciationRecords: v1("/pronunciations/records"),
} as const;

// 회화 관련 엔드포인트
export const CONVERSATION_ENDPOINTS = {
    conversations: v1("/conversations"),
    analyze: v1("/conversations/analyze"),
    next: v1("/conversations/next"),
    conversationRecords: v1("/conversations/records"),
} as const;

// 한 곳에서 import 가능한 통합 엔드포인트
export const ENDPOINTS = {
    user: USER_ENDPOINTS,
    speech: SPEECH_ENDPOINTS,
    practice: PRACTICE_ENDPOINTS,
    conversation: CONVERSATION_ENDPOINTS,
} as const;
