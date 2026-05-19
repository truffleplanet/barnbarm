/**
 * Server-side TTS — Gemini API native TTS.
 *
 * Wrapper around POST /api/v1/speech/audio. Returns the synthesized WAV
 * as base64; consumer decodes with AudioContext.decodeAudioData().
 *
 * Errors propagate as NormalizedApiError so the caller can branch on
 * AI_QUOTA_EXCEEDED / TTS_UNKNOWN_VOICE / etc.
 *
 * ⚠️ **raw Korean text only**. NEVER pass g2pk2 의 출력 (예: `좋아하는 음식이`
 * → `조아하는 음시기`) 또는 자모/음소 표기 (K-SAMPA `aa nn ng`, IPA 등) 를
 * 넘기지 마. Gemini TTS 는 받은 문자열을 그대로 발화하므로 g2pk2 표기를
 * 넣으면 어색한 발음 결과가 그대로 굳어진다. PronunciationResultItem.
 * standardPronunciation 같은 필드는 표시(strikethrough/비교)용이고 TTS 입력
 * 으로는 부적합 — 항상 raw 한글 원문 (item.original / inputText 등) 만 사용.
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
