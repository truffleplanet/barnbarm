"use client";

import { useRouter } from "next/navigation";
import { Header } from "@/components/shared/header";
import { SearchInput } from "@/features/speech/components/speech-search-input";
import { Mascot } from "@/components/shared/mascot";
import { TypeChip } from "@/features/pronunciation/components/type-chip";
import { SituationCard } from "@/features/conversation/components/situation-card";
import { ArrowRight, BookOpen, MessageCircle, Gamepad2, Search } from "lucide-react";
import Link from "next/link";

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
    {
        title: "발음 게임",
        description: "재미있는 게임으로 발음 실력을 키워보세요",
        icon: Gamepad2,
        href: "/games",
        color: "var(--color-warning)",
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
                {/* Hero section */}
                <section className="text-center py-12">
                    <div className="flex justify-center mb-6">
                        <Mascot mood="happy" size="lg" />
                    </div>
                    <h1 className="text-3xl md:text-4xl font-bold text-[var(--color-text-primary)] mb-4 text-balance">오늘은 어떤 발음을 공부해 볼까요~?</h1>
                    <p className="text-lg text-[var(--color-text-secondary)] mb-8">외국인을 위한 친절한 한국어 발음 학습 서비스</p>
                    <SearchInput onSubmit={handleSearch} placeholder="발음을 학습할 문장을 입력하세요" className="mx-auto" />
                </section>

                {/* Feature cards */}
                <section className="py-12">
                    <h2 className="text-xl font-bold text-[var(--color-text-primary)] mb-6 text-center">학습 방법 선택</h2>
                    <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
                        {features.map((feature) => (
                            <Link
                                key={feature.href}
                                href={feature.href}
                                className="group p-6 rounded-2xl bg-[var(--color-surface)] border border-[var(--color-border)] hover:border-[var(--color-primary-400)] hover:shadow-lg transition-all"
                            >
                                <div className="w-12 h-12 rounded-xl flex items-center justify-center mb-4" style={{ backgroundColor: feature.color }}>
                                    <feature.icon className="h-6 w-6 text-[var(--color-brown-500)]" />
                                </div>
                                <h3 className="font-bold text-[var(--color-text-primary)] mb-2 group-hover:text-[var(--color-primary-500)] transition-colors">{feature.title}</h3>
                                <p className="text-sm text-[var(--color-text-secondary)]">{feature.description}</p>
                                <div className="flex items-center gap-1 mt-4 text-sm font-medium text-[var(--color-primary-500)]">
                                    시작하기
                                    <ArrowRight className="h-4 w-4 group-hover:translate-x-1 transition-transform" />
                                </div>
                            </Link>
                        ))}
                    </div>
                </section>

                {/* Quick access sections */}
                <div className="grid grid-cols-1 md:grid-cols-2 gap-8 py-12">
                    {/* Quick pronunciation types */}
                    <section className="p-6 rounded-2xl bg-[var(--color-primary-100)] border border-[var(--color-primary-300)]">
                        <div className="flex items-center justify-between mb-4">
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

                    {/* Quick situations */}
                    <section className="p-6 rounded-2xl bg-[var(--color-brown-100)] border border-[var(--color-brown-200)]">
                        <div className="flex items-center justify-between mb-4">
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

                {/* Stats/info section */}
                <section className="py-12 text-center">
                    <div className="grid grid-cols-3 gap-4 max-w-lg mx-auto">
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

            {/* Footer */}
            <footer className="border-t border-[var(--color-border)] py-8">
                <div className="mx-auto max-w-5xl px-4 text-center text-sm text-[var(--color-text-secondary)]">
                    <p>© 2024 한국어 발음 연습. 외국인 학습자를 위한 친절한 발음 학습 서비스</p>
                </div>
            </footer>
        </div>
    );
}
