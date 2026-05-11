import { api } from "@/lib/api/client";
import { SPEECH_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type {
    PronunciationAnalysisResponse,
    SpeechBookmarkItem,
    SpeechBookmarkRequest,
    SpeechRecordCompletedResult,
    SpeechRecordRequestResult,
    SpeechRecordResult,
} from "@/features/speech/types/pronunciation-result";
import type { SpeechScriptCorrectionRequest, SpeechScriptCorrectionResponse } from "@/features/speech/types/script-correction";

export async function correctSpeechScript(body: SpeechScriptCorrectionRequest) {
    return api.post<SpeechScriptCorrectionResponse, SpeechScriptCorrectionRequest>(SPEECH_ENDPOINTS.scripts, body);
}

export async function analyzeSpeech(body: SpeechScriptCorrectionRequest) {
    return api.post<PronunciationAnalysisResponse, SpeechScriptCorrectionRequest>(SPEECH_ENDPOINTS.analyze, body);
}

export async function requestSpeechRecord(inputText: string, audio: Blob, fileName: string) {
    const formData = new FormData();
    formData.append("inputText", inputText);
    formData.append("audio", audio, fileName);

    return api.post<ApiResponse<SpeechRecordRequestResult>, FormData>(SPEECH_ENDPOINTS.records, formData);
}

export async function getSpeechRecord(jobId: string) {
    return api.get<ApiResponse<SpeechRecordResult>>(`${SPEECH_ENDPOINTS.records}/${jobId}`);
}

export async function saveSpeechBookmark(body: SpeechBookmarkRequest) {
    return api.post<void, SpeechBookmarkRequest>(SPEECH_ENDPOINTS.bookmarks, body);
}

export async function getSpeechBookmarks() {
    return api.get<ApiResponse<SpeechBookmarkItem[]>>(SPEECH_ENDPOINTS.bookmarks);
}

export async function deleteSpeechBookmark(bookmarkId: number) {
    return api.delete<void>(`${SPEECH_ENDPOINTS.bookmarks}/${bookmarkId}`);
}

function isCompletedResult(result: SpeechRecordResult): result is SpeechRecordCompletedResult {
    return Array.isArray(result);
}

function isPendingStatus(result: SpeechRecordResult): boolean {
    if (typeof result === "string") {
        return result === "PENDING" || result === "TRANSCRIBING" || result === "EVALUATING";
    }

    if (typeof result === "object" && result !== null && "status" in result) {
        return result.status === "PENDING" || result.status === "TRANSCRIBING" || result.status === "EVALUATING";
    }

    return false;
}

export async function pollSpeechRecord(
    jobId: string,
    options?: { intervalMs?: number; timeoutMs?: number; onProgress?: (status: string) => void },
) {
    const intervalMs = options?.intervalMs ?? 1500;
    const timeoutMs = options?.timeoutMs ?? 30000;
    const startedAt = Date.now();

    while (Date.now() - startedAt < timeoutMs) {
        const response = await getSpeechRecord(jobId);
        const { result } = response;

        if (isCompletedResult(result)) {
            return result;
        }

        if (!isPendingStatus(result)) {
            throw new Error("발음 분석 결과 형식을 확인할 수 없어요.");
        }

        const status = typeof result === "string" ? result : result.status;
        options?.onProgress?.(status);

        await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
    }

    throw new Error("발음 분석 결과를 기다리는 시간이 초과됐어요.");
}
