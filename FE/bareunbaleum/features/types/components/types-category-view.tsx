"use client";

interface PronunciationTypeItem {
    id: string;
    label: string;
    summary: string;
    description?: string;
    examples?: string[];
    available: boolean;
}

interface TypesCategoryViewProps {
    pronunciationTypes: PronunciationTypeItem[];
    onSelectType: (type: PronunciationTypeItem | any) => void;
}

export function TypesCategoryView({ pronunciationTypes, onSelectType }: TypesCategoryViewProps) {
    return (
        <section className="mx-auto flex max-w-5xl flex-col gap-5 py-6">
            <div className="space-y-3 text-center">
                <p className="text-sm font-medium text-[var(--color-brown-300)]">발음 모음</p>
                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">원하는 발음 유형을 골라 연습해 보세요</h1>
                <p className="mx-auto max-w-2xl text-sm text-[var(--color-text-secondary)]">발음 설명을 먼저 보고, 따라 말한 뒤 결과를 바로 확인할 수 있어요.</p>
            </div>

            <div className="grid grid-cols-2 gap-3 md:grid-cols-3">
                {pronunciationTypes.map((type) => (
                    <button key={type.id} type="button" onClick={() => onSelectType(type)} className="group text-left">
                        <div className="[perspective:1200px]">
                            <div className="relative h-28 rounded-[24px] transition-transform duration-500 [transform-style:preserve-3d] group-hover:[transform:rotateY(180deg)]">
                                <div className="absolute inset-0 flex items-center justify-center rounded-[24px] border border-[var(--color-border)] bg-[var(--color-primary-100)] px-4 py-5 shadow-[0_12px_24px_rgba(91,58,41,0.06)] [backface-visibility:hidden]">
                                    <p className="text-center text-xl font-bold leading-7 text-[var(--color-text-primary)]">{type.label}</p>
                                </div>
                                <div className="absolute inset-0 rounded-[24px] border border-[var(--color-border)] bg-[var(--color-primary-200)] px-4 py-4 shadow-[0_12px_24px_rgba(91,58,41,0.06)] [backface-visibility:hidden] [transform:rotateY(180deg)]">
                                    <div className="flex h-full flex-col justify-center">
                                        <p className="font-pretendard font-bold text-center text-sm leading-6 text-[var(--color-text-primary)]">{type.available ? type.summary : "준비 중입니다."}</p>
                                    </div>
                                </div>
                            </div>
                        </div>
                    </button>
                ))}
            </div>
        </section>
    );
}
