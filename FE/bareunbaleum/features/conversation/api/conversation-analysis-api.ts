import type { DrillPair, PronunciationResultItem } from "@/features/speech/types/pronunciation-result";
import { api } from "@/lib/api/client";
import { CONVERSATION_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";

type ConversationAnalyzeRequestResult = {
    jobId: string;
};

type ConversationAnalyzePendingStatus = "PENDING";
type ConversationAnalyzeErrorStatus = "ERROR";
type ConversationAnalyzeDoneStatus = "DONE";

export type ConversationAnalysisCompletedResult = {
    status?: "DONE";
    userAnswer: string;
    contextEvaluation: {
        score: number;
        grade: "우수" | "좋음" | "중간" | "나쁨";
        feedback: string;
    };
    pronunciationEvaluation: {
        wordResults: PronunciationResultItem[];
        /**
         * Utterance-level drill recommendations. Forwarded from
         * speech-worker when the conversation BE threads them through; not
         * yet guaranteed to be present, so callers should fall back to
         * ``[]`` when undefined. See AI/docs/contracts/be-ai-contract.md
         * ("drills (DrillPair) — ✅ 활성화").
         */
        drills?: DrillPair[] | null;
    };
    nextQuestion: string | null;
};

type ConversationAnalyzeResult =
    | ConversationAnalyzePendingStatus
    | ConversationAnalyzeErrorStatus
    | ConversationAnalyzeDoneStatus
    | {
          status: ConversationAnalyzePendingStatus | ConversationAnalyzeErrorStatus | ConversationAnalyzeDoneStatus;
      }
    | ConversationAnalysisCompletedResult;

export async function requestConversationAnalysis(sessionId: number, audio: Blob, fileName: string, nextQuestion?: string) {
    const formData = new FormData();
    formData.append("sessionId", String(sessionId));
    formData.append("audio", audio, fileName);
    if (nextQuestion) {
        formData.append("nextQuestion", nextQuestion);
    }

    const response = await api.post<ApiResponse<ConversationAnalyzeRequestResult>, FormData>(CONVERSATION_ENDPOINTS.analyze, formData);
    return response.result;
}

export async function getConversationAnalysis(jobId: string) {
    const response = await api.get<ApiResponse<ConversationAnalyzeResult>>(`${CONVERSATION_ENDPOINTS.analyze}/${jobId}`);
    return response.result;
}

function isCompletedResult(result: ConversationAnalyzeResult): result is ConversationAnalysisCompletedResult {
    return typeof result === "object" && result !== null && "userAnswer" in result && "contextEvaluation" in result && "pronunciationEvaluation" in result;
}

function getPendingStatus(result: ConversationAnalyzeResult): string | null {
    if (typeof result === "string") {
        return result === "PENDING" ? result : null;
    }

    if (typeof result === "object" && result !== null && "status" in result && typeof result.status === "string") {
        return result.status === "PENDING" ? result.status : null;
    }

    return null;
}

function getErrorStatus(result: ConversationAnalyzeResult): ConversationAnalyzeErrorStatus | null {
    if (typeof result === "string") {
        return result === "ERROR" ? result : null;
    }

    if (typeof result === "object" && result !== null && "status" in result && typeof result.status === "string") {
        return result.status === "ERROR" ? result.status : null;
    }

    return null;
}

function getDoneStatus(result: ConversationAnalyzeResult): ConversationAnalyzeDoneStatus | null {
    if (typeof result === "string") {
        return result === "DONE" ? result : null;
    }

    if (typeof result === "object" && result !== null && "status" in result && typeof result.status === "string") {
        return result.status === "DONE" ? result.status : null;
    }

    return null;
}

export async function pollConversationAnalysis(
    jobId: string,
    options?: { intervalMs?: number; timeoutMs?: number; onProgress?: (status: string) => void },
) {
    const intervalMs = options?.intervalMs ?? 1500;
    const timeoutMs = options?.timeoutMs ?? 30000;
    const startedAt = Date.now();

    while (Date.now() - startedAt < timeoutMs) {
        const result = await getConversationAnalysis(jobId);

        if (isCompletedResult(result)) {
            return result;
        }

        const errorStatus = getErrorStatus(result);
        if (errorStatus) {
            throw new Error("회화 분석에 실패했어요. 다시 시도해 주세요.");
        }

        const doneStatus = getDoneStatus(result);
        if (doneStatus) {
            throw new Error("회화 분석은 완료됐지만 결과 본문이 없어요. 응답 형식을 확인해 주세요.");
        }

        const status = getPendingStatus(result);
        if (!status) {
            throw new Error("회화 분석 결과 형식을 확인할 수 없어요.");
        }

        options?.onProgress?.(status);
        await new Promise((resolve) => window.setTimeout(resolve, intervalMs));
    }

    throw new Error("회화 분석 결과를 기다리는 시간이 초과됐어요.");
}
