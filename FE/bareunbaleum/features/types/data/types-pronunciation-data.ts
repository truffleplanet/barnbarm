import type { PracticeItem, PronunciationType } from "@/features/types/types/types-learning";

export const pronunciationTypes: PronunciationType[] = [
    {
        id: "h-deletion",
        label: "ㅎ탈락",
        summary: "뒤에 오는 소리에 따라 ㅎ 소리가 약해지거나 사라지는 발음 변화예요.",
        description: "ㅎ탈락 학습 콘텐츠는 준비 중입니다.",
        examples: ["좋아[조아]"],
        available: false,
    },
    {
        id: "aspiration",
        label: "격음화",
        summary: "이어 말할 때 일부 자음이 더 센 거센소리로 바뀌는 발음 변화예요.",
        description: "격음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["잡히다[자피다]"],
        available: false,
    },
    {
        id: "double-final",
        label: "겹받침",
        summary: "받침이 두 개인 글자에서 실제 소리가 달라지는 발음 규칙이에요.",
        description: "겹받침 학습 콘텐츠는 준비 중입니다.",
        examples: ["읽다[익따]"],
        available: false,
    },
    {
        id: "fortis",
        label: "경음화",
        summary: "일부 자음이 된소리로 강하게 바뀌는 발음 변화예요.",
        description: "경음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["학교[학꾜]"],
        available: false,
    },
    {
        id: "palatalization",
        label: "구개음화",
        summary: "일부 소리가 이 계열 소리를 만나 ㅈ이나 ㅊ처럼 바뀌는 발음 변화예요.",
        description: "구개음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["같이[가치]"],
        available: false,
    },
    {
        id: "nasalization",
        label: "비음화",
        summary: "자음이 ㄴ, ㅁ 같은 코소리로 바뀌는 발음 변화예요.",
        description: "비음화 학습 콘텐츠는 준비 중입니다.",
        examples: ["국물[궁물]"],
        available: false,
    },
    {
        id: "n-insertion",
        label: "사잇소리 ㄴ 첨가",
        summary: "발음을 쉽게 하기 위해 숨어 있던 ㄴ 소리가 덧나는 발음 변화예요.",
        description: "사잇소리 ㄴ 첨가 학습 콘텐츠는 준비 중입니다.",
        examples: ["색연필[생년필]"],
        available: false,
    },
    {
        id: "liaison",
        label: "연음",
        summary: "앞 음절 받침이 뒤 음절 첫소리와 이어져 발음되는 규칙이에요.",
        description: "연음 학습 콘텐츠는 준비 중입니다.",
        examples: ["꽃을[꼬츨]"],
        available: false,
    },
    {
        id: "liquidization",
        label: "유음화",
        summary: "ㄴ과 ㄹ이 서로 영향을 주어 ㄹ처럼 소리 나는 발음 변화예요.",
        description: "유음화는 ㄴ과 ㄹ이 만나 한쪽 또는 양쪽이 ㄹ 소리로 바뀌는 발음 변화예요.",
        examples: ["신라[실라]", "난로[날로]"],
        available: true,
    },
];

export const liquidizationPractice: PracticeItem[] = [
    {
        word: "신라",
        pronunciation: "[실라]",
        userPronunciation: "신라",
        analysisText: "유음화를 적용하면 [실라]로 더 자연스럽게 들려요.",
        correction: {
            original: "신라",
            corrected: "실라",
            explanation: "ㄴ과 ㄹ이 만나 ㄹ 소리가 강해져 [실라]로 들려요.",
        },
    },
    {
        word: "난로",
        pronunciation: "[날로]",
        userPronunciation: "난로",
        analysisText: "난로는 [날로]로 이어 읽으면 더 정확해요.",
        correction: {
            original: "난로",
            corrected: "날로",
            explanation: "ㄴ이 뒤의 ㄹ 영향을 받아 [날로]로 발음돼요.",
        },
    },
    {
        word: "논리",
        pronunciation: "[놀리]",
        userPronunciation: "논니",
        analysisText: "논리는 유음화를 적용해 [놀리]로 읽으면 더 정확해요.",
        correction: {
            original: "논니",
            corrected: "놀리",
            explanation: "ㄴ과 ㄹ이 이어질 때 유음화가 일어나 [놀리]가 돼요.",
        },
    },
    {
        word: "권력",
        pronunciation: "[궐력]",
        userPronunciation: "권녁",
        analysisText: "권력은 [궐력]처럼 읽어야 유음화가 잘 드러나요.",
        correction: {
            original: "권녁",
            corrected: "궐력",
            explanation: "받침 ㄴ이 뒤 ㄹ의 영향을 받아 ㄹ 계열 소리로 이어져요.",
        },
    },
    {
        word: "원래",
        pronunciation: "[월래]",
        userPronunciation: "원래",
        analysisText: "원래는 [월래]로 들리도록 읽어 보세요.",
        correction: {
            original: "원래",
            corrected: "월래",
            explanation: "유음화로 인해 ㄴ 받침이 ㄹ 소리로 바뀌어 [월래]가 돼요.",
        },
    },
];
