import { Suspense } from "react";
import SpeechPageClient from "@/features/speech/components/speech-page-client";

export default function SearchPage() {
    return (
        <Suspense fallback={null}>
            <SpeechPageClient />
        </Suspense>
    );
}
