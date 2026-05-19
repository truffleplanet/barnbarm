import { Suspense } from "react";
import SpeechBookmarkPageClient from "@/features/speech/components/speech-bookmark-page-client";

export default function SpeechBookmarksPage() {
    return (
        <Suspense fallback={null}>
            <SpeechBookmarkPageClient />
        </Suspense>
    );
}
