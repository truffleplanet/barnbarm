import type { PronunciationType } from "@/features/types/types/types-learning";

export const pronunciationTypes: PronunciationType[] = [
    {
        id: "h-deletion",
        label: "ㅎ탈락",
        summary: "ㅎ 소리가 다른 소리와 만나면서 약해지거나 사라지는 발음 변화예요.",
        description:
            "ㅎ탈락은 받침 ㅎ이나 ㅎ이 포함된 자음이 뒤에 오는 소리와 만나면서 ㅎ 발음이 없어지는 현상이에요. 자연스럽고 빠르게 발음하려고 할 때 자주 나타나요.",
        examples: ["좋아[조아]", "많이[마니]", "쌓이다[싸이다]"],
        available: true,
    },
    {
        id: "aspiration",
        label: "격음화",
        summary: "자음이 ㅎ의 영향을 받아 거센소리로 바뀌는 발음 변화예요.",
        description:
            "격음화는 ㄱ, ㄷ, ㅂ, ㅈ 같은 자음이 ㅎ과 만나면서 ㅋ, ㅌ, ㅍ, ㅊ처럼 거센소리로 변하는 현상이에요. 발음할 때 숨이 더 강하게 나와요.",
        examples: ["잡히다[자피다]", "좋다[조타]", "놓고[노코]"],
        available: true,
    },
    {
        id: "coda-neutralization",
        label: "평파열음화",
        summary: "받침 소리가 발음될 때 대표 소리로 단순하게 바뀌는 규칙이에요.",
        description:
            "평파열음화는 받침 위치에서 여러 자음이 ㄱ, ㄷ, ㅂ 같은 대표 소리로 바뀌어 발음되는 현상이에요. 한국어에서는 받침 발음이 제한되어 있어서 자연스럽게 단순화돼요.",
        examples: ["읽다[익따]", "밖[박]", "옷[옫]"],
        available: true,
    },
    {
        id: "tensification",
        label: "된소리되기",
        summary: "일부 자음이 된소리로 강하게 바뀌는 발음 변화예요.",
        description:
            "된소리되기는 특정 받침 뒤에서 예사소리가 ㄲ, ㄸ, ㅃ, ㅆ, ㅉ 같은 된소리로 변하는 현상이에요. 발음이 더 강하고 단단하게 들려요.",
        examples: ["학교[학꾜]", "국밥[국빱]", "입구[입꾸]"],
        available: true,
    },
    {
        id: "palatalization",
        label: "구개음화",
        summary: "ㄷ이나 ㅌ이 ㅣ 계열 모음을 만나 ㅈ, ㅊ처럼 바뀌는 발음 변화예요.",
        description:
            "구개음화는 ㄷ, ㅌ 받침 뒤에 ㅣ나 반모음 y 계열 소리가 오면서 각각 ㅈ, ㅊ 소리로 변하는 현상이에요. 더 자연스럽게 이어 발음하기 위해 나타나요.",
        examples: ["같이[가치]", "굳이[구지]", "해돋이[해도지]"],
        available: true,
    },
    {
        id: "nasalization",
        label: "비음화",
        summary: "자음이 ㄴ이나 ㅁ 같은 코소리로 바뀌는 발음 변화예요.",
        description:
            "비음화는 받침 자음이 뒤에 오는 비음의 영향을 받아 ㄴ, ㅁ, ㅇ 같은 코소리로 변하는 현상이에요. 발음이 훨씬 부드럽고 자연스럽게 이어져요.",
        examples: ["국물[궁물]", "앞문[암문]", "닫는[단는]"],
        available: true,
    },
    {
        id: "n-insertion",
        label: "ㄴ 첨가",
        summary: "발음을 자연스럽게 하기 위해 ㄴ 소리가 새로 들어가는 현상이에요.",
        description:
            "ㄴ 첨가는 두 단어가 이어질 때 발음을 쉽게 하기 위해 원래 없던 ㄴ 소리가 추가되는 현상이에요. 주로 모음과 이 계열 소리 사이에서 나타나요.",
        examples: ["색연필[생년필]", "담요[담뇨]", "깻잎[깬닙]"],
        available: true,
    },
    {
        id: "liaison",
        label: "연음법칙",
        summary: "앞 음절의 받침이 뒤 음절 첫소리와 이어져 발음되는 규칙이에요.",
        description:
            "연음법칙은 뒤 음절이 모음으로 시작할 때 앞 음절의 받침이 자연스럽게 넘어가 이어 발음되는 현상이에요. 한국어에서 매우 자주 나타나는 발음 규칙이에요.",
        examples: ["꽃을[꼬츨]", "먹어[머거]", "앞에[아페]"],
        available: true,
    },
    {
        id: "liquidization",
        label: "유음화",
        summary: "ㄴ과 ㄹ이 만나 ㄹ 소리로 변하는 발음 변화예요.",
        description:
            "유음화는 ㄴ과 ㄹ이 이어질 때 발음을 부드럽게 하기 위해 ㄴ이 ㄹ로 바뀌거나 둘 다 ㄹ처럼 발음되는 현상이에요.",
        examples: ["신라[실라]", "난로[날로]", "칼날[칼랄]"],
        available: true,
    },
    {
        id: "cluster-simplification",
        label: "자음군단순화",
        summary: "겹받침에서 한 자음만 남기고 나머지 자음은 발음하지 않는 규칙이에요.",
        description:
            "자음군단순화는 두 개 이상의 자음으로 이루어진 겹받침에서 실제 발음할 때 한 자음만 남고 다른 자음은 생략되는 현상이에요.",
        examples: ["넓다[널따]", "읽고[일꼬]", "앉다[안따]"],
        available: true,
    },
];
