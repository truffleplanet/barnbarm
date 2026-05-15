"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { ArrowRight, BookOpen, MessageCircle, Search } from "lucide-react";

import { Mascot } from "@/components/shared/mascot";
import { Header } from "@/components/shared/header";
import { SituationCard } from "@/features/conversation/components/situation-card";
import { TypeChip } from "@/features/pronunciation/components/type-chip";
import { SearchInput } from "@/features/speech/components/speech-search-input";

const features = [
    {
        title: "발음 검색",
        description: "문장이나 단어를 입력하고 올바른 발음을 학습하세요",
        icon: Search,
        href: "/speech",
        color: "var(--color-primary-400)",
    },
    {
        title: "발음 모음",
        description: "연음화, 구개음화 등 발음 유형별로 학습하세요",
        icon: BookOpen,
        href: "/types",
        color: "var(--color-brown-300)",
    },
    {
        title: "실전 회화",
        description: "상황별 회화 문장으로 실전 연습을 해보세요",
        icon: MessageCircle,
        href: "/conversation",
        color: "var(--color-success)",
    },
];

const quickTypes = [
    { id: "RESYLLABIFICATION", label: "연음화" },
    { id: "PALATALIZATION", label: "구개음화" },
    { id: "ASPIRATION", label: "격음화" },
];

const quickSituations = [
    { id: "greeting", label: "인사하기" },
    { id: "restaurant", label: "식당" },
    { id: "travel", label: "여행" },
];

export default function HomePage() {
    const router = useRouter();

    const handleSearch = (text: string) => {
        router.push(`/speech?q=${encodeURIComponent(text)}`);
    };

    return (
        <div className="min-h-screen bg-[var(--color-bg)]">
            <Header />

            <main className="mx-auto max-w-5xl px-4 py-8">
                <section className="py-12 text-center">
                    <div className="mb-6 flex justify-center">
                        <Mascot mood="happy" size="lg" />
                    </div>
                    <h1 className="mb-4 text-balance text-3xl font-bold text-[var(--color-text-primary)] md:text-4xl">오늘은 어떤 발음을 공부해 볼까요?</h1>
                    <p className="mb-8 text-lg text-[var(--color-text-secondary)]">외국인을 위한 친절한 한국어 발음 학습 서비스</p>
                    <SearchInput onSubmit={handleSearch} placeholder="발음을 학습할 문장을 입력하세요" className="mx-auto" />
                </section>

                <section className="py-12">
                    <h2 className="mb-6 text-center text-xl font-bold text-[var(--color-text-primary)]">학습 방법 선택</h2>
                    <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
                        {features.map((feature) => (
                            <Link
                                key={feature.href}
                                href={feature.href}
                                className="group rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 transition-all hover:border-[var(--color-primary-400)] hover:shadow-lg"
                            >
                                <div className="mb-4 flex h-12 w-12 items-center justify-center rounded-xl" style={{ backgroundColor: feature.color }}>
                                    <feature.icon className="h-6 w-6 text-[var(--color-brown-500)]" />
                                </div>
                                <h3 className="mb-2 font-bold text-[var(--color-text-primary)] transition-colors group-hover:text-[var(--color-primary-500)]">{feature.title}</h3>
                                <p className="text-sm text-[var(--color-text-secondary)]">{feature.description}</p>
                                <div className="mt-4 flex items-center gap-1 text-sm font-medium text-[var(--color-primary-500)]">
                                    시작하기
                                    <ArrowRight className="h-4 w-4 transition-transform group-hover:translate-x-1" />
                                </div>
                            </Link>
                        ))}
                    </div>
                </section>

                <div className="grid grid-cols-1 gap-8 py-12 md:grid-cols-2">
                    <section className="rounded-2xl border border-[var(--color-primary-300)] bg-[var(--color-primary-100)] p-6">
                        <div className="mb-4 flex items-center justify-between">
                            <h3 className="font-bold text-[var(--color-text-primary)]">인기 발음 유형</h3>
                            <Link href="/types" className="text-sm font-medium text-[var(--color-primary-500)] hover:underline">
                                전체 보기
                            </Link>
                        </div>
                        <div className="flex flex-wrap gap-3">
                            {quickTypes.map((type) => (
                                <Link key={type.id} href={`/types?type=${type.id}`}>
                                    <TypeChip label={type.label} />
                                </Link>
                            ))}
                        </div>
                    </section>

                    <section className="rounded-2xl border border-[var(--color-brown-200)] bg-[var(--color-brown-100)] p-6">
                        <div className="mb-4 flex items-center justify-between">
                            <h3 className="font-bold text-[var(--color-text-primary)]">인기 상황 회화</h3>
                            <Link href="/conversation" className="text-sm font-medium text-[var(--color-primary-500)] hover:underline">
                                전체 보기
                            </Link>
                        </div>
                        <div className="space-y-2">
                            {quickSituations.map((situation) => (
                                <Link key={situation.id} href={`/conversation?situation=${situation.id}`}>
                                    <SituationCard title={situation.label} />
                                </Link>
                            ))}
                        </div>
                    </section>
                </div>

                <section className="py-12 text-center">
                    <div className="mx-auto grid max-w-lg grid-cols-3 gap-4">
                        <div className="p-4">
                            <p className="text-3xl font-bold text-[var(--color-primary-500)]">50+</p>
                            <p className="text-sm text-[var(--color-text-secondary)]">발음 규칙</p>
                        </div>
                        <div className="p-4">
                            <p className="text-3xl font-bold text-[var(--color-primary-500)]">200+</p>
                            <p className="text-sm text-[var(--color-text-secondary)]">예시 단어</p>
                        </div>
                        <div className="p-4">
                            <p className="text-3xl font-bold text-[var(--color-primary-500)]">100+</p>
                            <p className="text-sm text-[var(--color-text-secondary)]">회화 문장</p>
                        </div>
                    </div>
                </section>
            </main>

            <footer className="border-t border-[var(--color-border)] py-8">
                <div className="mx-auto max-w-5xl px-4 text-center text-sm text-[var(--color-text-secondary)]">
                    <p>© 2024 한국어 발음 연습. 외국인 학습자를 위한 친절한 발음 학습 서비스</p>
                </div>
            </footer>
        </div>
    );
}
