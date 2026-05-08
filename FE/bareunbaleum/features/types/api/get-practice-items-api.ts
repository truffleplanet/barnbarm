import { api } from "@/lib/api/client";
import { PRACTICE_ENDPOINTS } from "@/lib/api/endpoints";
import type { ApiResponse } from "@/lib/api/types";
import type { PracticeItem } from "@/features/types/types/types-learning";

type PracticeItemResponse = {
    practiceId?: number;
    datasetId?: number;
    originalText: string;
    pronunciation: string;
};

type PracticeItemsResponse = ApiResponse<PracticeItemResponse[]>;

export async function getPracticeItems(category: string): Promise<PracticeItem[]> {
    const response = await api.get<PracticeItemsResponse>(PRACTICE_ENDPOINTS.pronunciation, {
        params: {
            pronunciationType: category,
        },
        auth: true,
    });

    return response.result.map((item, index) => ({
        practiceId: item.practiceId ?? item.datasetId ?? index,
        word: item.originalText,
        pronunciation: item.pronunciation,
    }));
}
