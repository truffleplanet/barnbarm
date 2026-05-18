import { api } from "@/lib/api/client";
import { SPEECH_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type {
    PronunciationAnalysisResponse,
    PronunciationResultItem,
    SpeechBookmarkItem,
    SpeechBookmarkRequest,
    SpeechRecordCompletedResult,
    SpeechRecordRequestResult,
    SpeechRecordResult,
} from "@/features/speech/types/pronunciation-result";
import type { SpeechScriptCorrectionRequest, SpeechScriptCorrectionResponse } from "@/features/speech/types/script-correction";
import { reportError, reportInfo } from "@/lib/reporter";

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

/**
 * Fetch a single bookmark snapshot by id. BE 단에는 별도 단건 엔드포인트가
 * 없어 리스트를 한 번 받아 client-side find로 채운다. "다시 풀기" 진입
 * 시점에 sessionStorage 캐시가 miss 했을 때 폴백으로 사용된다. 캐시가
 * hit 했다면 ``getBookmarkRetrySnapshot(id)`` 로 끝나므로 이 함수는 호출되지
 * 않는다.
 */
export async function getSpeechBookmark(bookmarkId: number): Promise<SpeechBookmarkItem | null> {
    const response = await getSpeechBookmarks();
    return response.result.find((item) => item.id === bookmarkId) ?? null;
}

export async function deleteSpeechBookmark(bookmarkId: number) {
    return api.delete<void>(`${SPEECH_ENDPOINTS.bookmarks}/${bookmarkId}`);
}

/**
 * P2.11 — 기존 북마크에 retry 시도를 기록한다.
 * 응답의 `previousUserPronunciation`/`attemptCount`/`lastAttemptedAt`을 활용해 비교 뷰를 그릴 수 있다.
 */
export async function recordBookmarkRetryAttempt(
    bookmarkId: number,
    body: SpeechBookmarkRequest,
): Promise<SpeechBookmarkItem> {
    const { original: _original, standardPronunciation: _standard, ...payload } = body;
    return api.patch<SpeechBookmarkItem, typeof payload>(
        `${SPEECH_ENDPOINTS.bookmarks}/${bookmarkId}/attempt`,
        payload,
    );
}

function isCompletedResult(result: SpeechRecordResult): result is SpeechRecordCompletedResult | PronunciationResultItem[] {
    // New wire: { wordResults, drills? }
    if (typeof result === "object" && result !== null && !Array.isArray(result) && "wordResults" in result) {
        return true;
    }
    // Legacy wire: plain PronunciationResultItem[]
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
    options?: {
        intervalMs?: number;
        timeoutMs?: number;
        onProgress?: (status: string, meta?: { elapsedMs: number; iteration: number }) => void;
    },
): Promise<SpeechRecordCompletedResult> {
    const intervalMs = options?.intervalMs ?? 1500;
    const timeoutMs = options?.timeoutMs ?? 30000;
    const startedAt = Date.now();
    let lastReportedStatus: string | null = null;
    let iteration = 0;

    while (Date.now() - startedAt < timeoutMs) {
        const elapsedMs = Date.now() - startedAt;
        const response = await getSpeechRecord(jobId);
        const { result } = response;
        iteration += 1;

        if (isCompletedResult(result)) {
            // Normalize to SpeechRecordCompletedResult regardless of legacy/new wire shape.
            if (Array.isArray(result)) {
                return { wordResults: result as PronunciationResultItem[] };
            }
            return result as SpeechRecordCompletedResult;
        }

        if (!isPendingStatus(result)) {
            throw new Error("발음 분석 결과 형식을 확인할 수 없어요.");
        }

        const status = typeof result === "string" ? result : result.status;

        // status 전환 시점에만 onProgress + reportInfo (throttle)
        if (status !== lastReportedStatus) {
            lastReportedStatus = status;
            options?.onProgress?.(status, { elapsedMs, iteration });
            reportInfo("poll status transition", {
                context: "speech-poll",
                jobId,
                pollStatus: status,
                elapsedMs,
                iteration,
            });
        }

        await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
    }

    const elapsedMs = Date.now() - startedAt;
    const timeoutErr = new Error("발음 분석 결과를 기다리는 시간이 초과됐어요.");
    reportError(timeoutErr, {
        context: "speech-poll",
        jobId,
        elapsedMs,
        lastStatus: lastReportedStatus ?? "unknown",
        code: "poll_timeout",
    });
    throw timeoutErr;
}
