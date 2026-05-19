import { Suspense } from "react";
import AnalyticsPageClient from "@/features/user-analytics/components/analytics-page-client";

export const metadata = {
    title: "학습 분석 | 바른발음",
    description: "최근 연습 흐름, 약점 음운 변화, 추천 문장을 한 화면에서 확인하세요.",
};

// analytics-page-client 가 useSearchParams 를 사용하므로 Suspense 경계 필요.
export const dynamic = "force-dynamic";

export default function MyPage() {
    return (
        <Suspense fallback={null}>
            <AnalyticsPageClient />
        </Suspense>
    );
}
