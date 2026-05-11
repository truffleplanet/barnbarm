import type { PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { api } from "@/lib/api/client";
import { PRACTICE_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";

type PracticePronunciationRecordRequestResult = {
    jobId: string;
};

type PracticePronunciationRecordProcessingStatus = "PENDING" | "TRANSCRIBING" | "EVALUATING";

type PracticePronunciationRecordPendingResult =
    | PracticePronunciationRecordProcessingStatus
    | {
          status: PracticePronunciationRecordProcessingStatus;
      };

type PracticePronunciationRecordCompletedResult = PronunciationResultItem[] | string | Record<string, unknown>;

type PracticePronunciationRecordResult = PracticePronunciationRecordPendingResult | PracticePronunciationRecordCompletedResult;

export async function requestPracticePronunciationRecord(inputText: string, analysisType: string, audio: Blob, fileName: string) {
    const formData = new FormData();
    formData.append("inputText", inputText);
    formData.append("analysisType", analysisType);
    formData.append("audio", audio, fileName);

    return api.post<ApiResponse<PracticePronunciationRecordRequestResult>, FormData>(PRACTICE_ENDPOINTS.pronunciationRecords, formData);
}

export async function getPracticePronunciationRecord(jobId: string) {
    return api.get<ApiResponse<PracticePronunciationRecordResult>>(`${PRACTICE_ENDPOINTS.pronunciationRecords}/${jobId}`);
}

function isPendingStatus(result: PracticePronunciationRecordResult): boolean {
    if (typeof result === "string") {
        return result === "PENDING" || result === "TRANSCRIBING" || result === "EVALUATING";
    }

    if (Array.isArray(result)) {
        return false;
    }

    if (typeof result === "object" && result !== null && "status" in result) {
        const status = result.status;
        return status === "PENDING" || status === "TRANSCRIBING" || status === "EVALUATING";
    }

    return false;
}

function getPendingStatus(result: PracticePronunciationRecordResult): PracticePronunciationRecordProcessingStatus | null {
    if (typeof result === "string") {
        return result === "PENDING" || result === "TRANSCRIBING" || result === "EVALUATING" ? result : null;
    }

    if (Array.isArray(result)) {
        return null;
    }

    if (typeof result === "object" && result !== null && "status" in result) {
        const status = result.status;
        return status === "PENDING" || status === "TRANSCRIBING" || status === "EVALUATING" ? status : null;
    }

    return null;
}

export async function pollPracticePronunciationRecord(
    jobId: string,
    options?: { intervalMs?: number; timeoutMs?: number; onProgress?: (status: string) => void },
) {
    const intervalMs = options?.intervalMs ?? 1500;
    const timeoutMs = options?.timeoutMs ?? 30000;
    const startedAt = Date.now();

    while (Date.now() - startedAt < timeoutMs) {
        const response = await getPracticePronunciationRecord(jobId);
        const { result } = response;

        if (!isPendingStatus(result)) {
            return result;
        }

        const status = getPendingStatus(result);
        if (status) {
            options?.onProgress?.(status);
        }

        await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
    }

    throw new Error("발음 평가 응답이 지연되고 있어요. 잠시 후 다시 시도해 주세요.");
}
