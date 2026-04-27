"use client";

import { CheckCircle2, ChevronRight, LockKeyhole, Trash2 } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Mascot } from "@/components/shared/mascot";
import { Button } from "@/components/ui/button";

const sideSections = [
  {
    title: "내 정보",
    items: ["계정 관리"],
  },
  {
    title: "교육",
    items: ["학습 내역", "저장한 검색 내역"],
  },
  {
    title: "게임",
    items: ["게임 내역"],
  },
];

export default function MyPage() {
  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto max-w-6xl px-4 pb-8 pt-12 sm:px-6 sm:pb-10 sm:pt-14 lg:px-8 lg:pt-16">
        <div className="grid items-start gap-6 lg:grid-cols-[190px_minmax(0,1fr)] lg:gap-8">
          <aside className="rounded-[24px] border border-[var(--color-border)] bg-[#fdfaf4] p-4 shadow-[0_10px_30px_rgba(91,58,41,0.04)]">
            <div className="space-y-4">
              {sideSections.map((section) => (
                <section key={section.title}>
                  <h2 className="text-sm font-bold text-[var(--color-text-primary)]">{section.title}</h2>
                  <div className="mt-2.5 space-y-1.5">
                    {section.items.map((item, index) => {
                      const isActive = section.title === "내 정보" && index === 0;
                      return (
                        <button
                          key={item}
                          type="button"
                          className={`flex w-full items-center justify-between rounded-2xl px-3 py-2.5 text-left text-[13px] transition-colors ${
                            isActive
                              ? "bg-[#f7efe2] font-medium text-[var(--color-text-primary)]"
                              : "text-[var(--color-text-secondary)] hover:bg-[#fbf5ea] hover:text-[var(--color-text-primary)]"
                          }`}
                        >
                          <span>{item}</span>
                          <ChevronRight className="h-4 w-4" />
                        </button>
                      );
                    })}
                  </div>
                </section>
              ))}
            </div>
          </aside>

          <section>
            <div className="mb-4 text-center">
              <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">계정 관리</h1>
            </div>

            <section className="mb-5">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h2 className="text-base font-bold text-[var(--color-text-primary)]">기본 정보</h2>
                <Button className="h-10 rounded-2xl bg-[var(--color-brown-400)] px-4 text-sm text-[var(--color-primary-100)] hover:bg-[var(--color-brown-300)]">
                  수정
                </Button>
              </div>
              <div className="rounded-[28px] border border-[var(--color-border)] bg-[#fffdf9] p-5 shadow-[0_14px_34px_rgba(91,58,41,0.05)]">
                <div className="flex flex-col items-center text-center">
                  <div className="rounded-full bg-[#fbf4e8] p-4">
                    <Mascot mood="happy" size="md" />
                  </div>

                  <p className="mt-4 text-xl font-bold text-[var(--color-text-primary)] sm:text-2xl">김 밤밤</p>

                  <div className="mt-4 flex flex-col items-center gap-2 sm:flex-row sm:gap-3">
                    <p className="text-sm font-bold text-[var(--color-text-primary)] sm:text-base">
                      barnbarnd@gmail.com
                    </p>
                    <div className="inline-flex items-center gap-2 rounded-full bg-[#f8f2e8] px-3 py-1.5 text-xs font-medium text-[#5ea66c]">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      인증완료
                    </div>
                  </div>

                </div>
              </div>
            </section>

            <section className="mb-5">
              <h2 className="mb-2.5 text-base font-bold text-[var(--color-text-primary)]">비밀번호</h2>
              <div className="flex flex-col gap-3 rounded-[24px] border border-[var(--color-border)] bg-[#fffdf9] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.04)] sm:flex-row sm:items-center sm:justify-between">
                <p className="text-sm text-[var(--color-text-primary)] sm:text-base">최근 업데이트 : 2025-03-10</p>
                <Button className="h-10 rounded-2xl bg-[var(--color-brown-400)] px-4 text-sm text-[var(--color-primary-100)] hover:bg-[var(--color-brown-300)]">
                  <LockKeyhole className="h-3.5 w-3.5" />
                  비밀번호 변경
                </Button>
              </div>
            </section>

            <section>
              <h2 className="mb-2.5 text-base font-bold text-[var(--color-text-primary)]">계정 삭제</h2>
              <div className="flex flex-col gap-3 rounded-[24px] border border-[var(--color-border)] bg-[#fffdf9] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.04)] sm:flex-row sm:items-center sm:justify-between">
                <p className="max-w-xl text-sm leading-5 text-[var(--color-text-primary)]">
                  계정 삭제 시 프로필 및 음성 테스트 정보가 삭제됩니다.
                </p>
                <Button className="h-10 rounded-2xl bg-[var(--color-brown-400)] px-4 text-sm text-[var(--color-primary-100)] hover:bg-[var(--color-brown-300)]">
                  <Trash2 className="h-3.5 w-3.5" />
                  삭제하기
                </Button>
              </div>
            </section>
          </section>
        </div>
      </main>
    </div>
  );
}
