import { api } from "@/lib/api/client";
import { SPEECH_ENDPOINTS } from "@/lib/api/endpoints";
import type { SpeechScriptCorrectionRequest, SpeechScriptCorrectionResponse } from "@/features/speech/types/script-correction";

export async function correctSpeechScript(body: SpeechScriptCorrectionRequest) {
    return api.post<SpeechScriptCorrectionResponse, SpeechScriptCorrectionRequest>(SPEECH_ENDPOINTS.scripts, body);
}

export async function analyzeSpeech(body: SpeechScriptCorrectionRequest) {
    return api.post<SpeechScriptCorrectionResponse, SpeechScriptCorrectionRequest>(SPEECH_ENDPOINTS.analyze, body);
}
