import { api } from "@/lib/api/client"
import { CONVERSATION_ENDPOINTS } from "@/lib/api/endpoints"
import type { ApiResponse } from "@/lib/api/types"

type ConversationCategory =
  | "SHOPPING"
  | "EMERGENCY"
  | "DIRECTIONS"
  | "TRANSPORTATION"
  | "MEDICAL"
  | "ACCOMMODATION"
  | "BANKING"
  | "WORK_AND_SCHOOL"
  | "LEISURE"

type CreateConversationSessionResult = {
  sessionId: number
  question: string
}

export async function createConversationSession(category: ConversationCategory): Promise<CreateConversationSessionResult> {
  const response = await api.post<ApiResponse<CreateConversationSessionResult>>(CONVERSATION_ENDPOINTS.conversations, undefined, {
    params: { category },
    auth: true,
  })

  return response.result
}
