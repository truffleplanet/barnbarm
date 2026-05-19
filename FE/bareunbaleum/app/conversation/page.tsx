import { Suspense } from "react";
import ConversationPageClient from "@/features/conversation/components/conversation-page-client";

export const metadata = {
    title: "실전 회화 | 바른발음",
    description: "상황별 회화 시나리오로 발음과 맥락을 함께 연습합니다.",
};

// conversation-page-client 가 useSearchParams 등 client-only hook 을 호출하므로
// page-level 에서 Suspense 경계로 감싼다.
// page 자체가 client 이면 force-dynamic 이 무시되어 prerender 단계 CSR bailout
// 빌드 실패가 재발하므로, server 로 분리하고 client 부분만 Suspense 안에 mount.
export const dynamic = "force-dynamic";

export default function ConversationPage() {
    return (
        <Suspense fallback={null}>
            <ConversationPageClient />
        </Suspense>
    );
}
