import { Suspense } from "react";
import PlacementPageClient from "@/features/placement/components/placement-page-client";

export const metadata = {
    title: "맞춤 진단 | 바른발음",
    description: "첫 진입 학습자를 위한 발음 진단 — 레벨과 약점을 한 번에 측정합니다.",
};

// placement-page-client 가 useSearchParams 를 사용하므로 Suspense 경계 필요.
export const dynamic = "force-dynamic";

export default function PlacementPage() {
    return (
        <Suspense fallback={null}>
            <PlacementPageClient />
        </Suspense>
    );
}
