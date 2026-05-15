/**
 * WS5 — severity 별 색상·아이콘·레이블 매핑.
 * Tailwind 토큰은 임의 값 없이 팔레트 클래스만 사용.
 */

export type Severity = "info" | "warn" | "error";

export interface SeverityStyle {
    /** Tailwind text-color class */
    textColor: string;
    /** Tailwind bg-color class (10% opacity variant) */
    bgColor: string;
    /** Tailwind border-color class */
    borderColor: string;
    /** lucide-react 아이콘 이름 (import 측에서 resolve) */
    iconName: "Lightbulb" | "TriangleAlert" | "X";
    /** 사용자 표시용 한국어 레이블 */
    label: string;
}

const SEVERITY_MAP: Record<Severity, SeverityStyle> = {
    info: {
        textColor: "text-blue-500",
        bgColor: "bg-blue-50",
        borderColor: "border-blue-200",
        iconName: "Lightbulb",
        label: "참고",
    },
    warn: {
        textColor: "text-amber-500",
        bgColor: "bg-amber-50",
        borderColor: "border-amber-200",
        iconName: "TriangleAlert",
        label: "주의",
    },
    error: {
        textColor: "text-red-500",
        bgColor: "bg-red-50",
        borderColor: "border-red-200",
        iconName: "X",
        label: "오류",
    },
};

/**
 * severity 값을 받아 색상·아이콘·레이블 스타일 객체를 반환한다.
 * 알 수 없는 값은 `warn` 으로 폴백.
 */
export function getSeverityStyle(severity: Severity | string): SeverityStyle {
    if (severity in SEVERITY_MAP) {
        return SEVERITY_MAP[severity as Severity];
    }
    return SEVERITY_MAP.warn;
}

/**
 * PronunciationFeedback.type 문자열을 severity 로 변환하는 헬퍼.
 * 현재 BE 가 내려주는 type 접두사 패턴 기준:
 *   "오류.*" | "ERROR.*" → error
 *   "주의.*" | "WARN.*"  → warn
 *   나머지              → info
 */
export function feedbackTypeToSeverity(type: string): Severity {
    const t = type.toLowerCase();
    if (t.startsWith("오류") || t.startsWith("error")) return "error";
    if (t.startsWith("주의") || t.startsWith("warn")) return "warn";
    return "info";
}
