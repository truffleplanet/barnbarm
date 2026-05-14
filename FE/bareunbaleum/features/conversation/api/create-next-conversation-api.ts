import { api } from "@/lib/api/client";
import { CONVERSATION_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";

type CreateNextConversationRequest = {
    sessionId: number;
    nextQuestion: string;
};

type CreateNextConversationResult = {
    sessionId: number;
    question: string;
};

export async function createNextConversation(body: CreateNextConversationRequest) {
    const response = await api.post<ApiResponse<CreateNextConversationResult>, CreateNextConversationRequest>(CONVERSATION_ENDPOINTS.next, body, {
        auth: true,
    });

    return response.result;
}
