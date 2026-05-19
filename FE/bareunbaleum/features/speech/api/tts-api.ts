/**
 * Server-side TTS — Gemini API native TTS.
 *
 * Wrapper around POST /api/v1/speech/audio. Returns the synthesized WAV
 * as base64; consumer decodes with AudioContext.decodeAudioData().
 *
 * Errors propagate as NormalizedApiError so the caller can branch on
 * AI_QUOTA_EXCEEDED / TTS_UNKNOWN_VOICE / etc.
 */

import { api } from "@/lib/api/client";
import { SPEECH_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";

export interface TTSAudioResult {
    audioBase64: string;
    mime: string;
    sampleRate: number;
    voiceId: string;
}

interface TTSRequest {
    text: string;
    voiceId: string;
}

export async function requestGeminiTTS(text: string, voiceId: string): Promise<TTSAudioResult> {
    const resp = await api.post<ApiResponse<TTSAudioResult>, TTSRequest>(
        SPEECH_ENDPOINTS.audio,
        { text, voiceId },
    );
    return resp.result;
}
