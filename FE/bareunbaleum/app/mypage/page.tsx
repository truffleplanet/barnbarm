import AnalyticsPageClient from "@/features/user-analytics/components/analytics-page-client";

export const metadata = {
    title: "학습 분석 | 바른발음",
    description: "최근 연습 흐름, 약점 음운 변화, 추천 문장을 한 화면에서 확인하세요.",
};

export default function MyPage() {
    return <AnalyticsPageClient />;
}
