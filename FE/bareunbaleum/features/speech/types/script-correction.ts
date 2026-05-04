import type { ApiResponse } from "@/lib/api/types";

export interface SpeechScriptCorrectionRequest {
    inputText: string;
}

export interface SpeechScriptCorrectionResult {
    original: string;
    processed: string;
}

export type SpeechScriptCorrectionResponse = ApiResponse<SpeechScriptCorrectionResult>;
