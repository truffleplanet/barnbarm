"use client";

import { useEffect, useRef, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LineChart, LogOut, Menu, User } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
    Dialog,
    DialogContent,
    DialogDescription,
    DialogFooter,
    DialogHeader,
    DialogTitle,
} from "@/components/ui/dialog";
import { Sheet, SheetClose, SheetContent, SheetHeader, SheetTitle, SheetTrigger } from "@/components/ui/sheet";
import { Tooltip, TooltipContent, TooltipTrigger } from "@/components/ui/tooltip";
import { showSuccessToast, showWarningToast } from "@/lib/toast";
import { logout } from "@/features/auth/api/logout-api";
import { LoginDialog } from "@/features/auth/components/login-dialog";
import { loadProfile, resetProfileCache } from "@/features/auth/utils/profile-cache";
import {
    AUTH_CHANGE_EVENT,
    AUTH_REQUIRED_EVENT,
    type AuthRequiredReason,
    clearAuthTokens,
    getAccessToken,
} from "@/lib/auth/token-store";
import { cn } from "@/lib/utils";
import { useIsMobile } from "@/components/ui/use-mobile";

/**
 * P3.15 — placement skip cooldown.
 * "나중에" 클릭 시 localStorage 에 타임스탬프를 기록하고 7일간 dialog 를 숨긴다.
 */
const PLACEMENT_SKIP_KEY = "placement_skipped_at";
const PLACEMENT_SKIP_TTL_MS = 7 * 24 * 60 * 60 * 1000; // 7 days

function shouldShowPlacementDialog(placementCompleted: boolean, pathname: string): boolean {
    if (placementCompleted) return false;
    // /onboarding 경로에 있을 때는 dialog 억제 (이미 거기 있으니까)
    if (pathname.startsWith("/onboarding")) return false;
    try {
        const raw = localStorage.getItem(PLACEMENT_SKIP_KEY);
        if (!raw) return true;
        const ts = Number(raw);
        if (!Number.isFinite(ts)) return true;
        return Date.now() - ts > PLACEMENT_SKIP_TTL_MS;
    } catch {
        return true;
    }
}

function recordPlacementSkip(): void {
    try {
        localStorage.setItem(PLACEMENT_SKIP_KEY, String(Date.now()));
    } catch {
        // localStorage 접근 불가 시 무시 — dialog가 다음 로드에 다시 나타남
    }
}

const navItems = [
    { href: "/speech", label: "발음 검색" },
    { href: "/types", label: "발음 유형" },
    { href: "/conversation", label: "실전 회화" },
    // P3.15 — placement test 진입 링크. 자동 redirect 전 폴백 진입점 역할.
    { href: "/onboarding/placement", label: "맞춤 진단" },
];

/**
 * Small chip showing the user's consecutive learning streak. Hidden when
 * the BE response didn't include ``attendanceStreak`` (legacy or
 * unauthenticated) or when the value is zero.
 */
function StreakChip({ streak }: { streak: number }) {
    if (streak <= 0) return null;
    const label = streak === 1 ? "1일째" : `${streak}일 연속`;
    const isSingleDigit = streak < 10;

    return (
        <Tooltip>
            <TooltipTrigger asChild>
                <span
                    className={cn(
                        "inline-flex select-none items-center gap-1 rounded-full bg-[var(--color-brown-400)] px-2.5 py-1 font-medium text-[var(--color-primary-100)]",
                        isSingleDigit ? "text-xs" : "text-xs",
                    )}
                    aria-label={`연속 학습 ${label}`}
                    role="status"
                >
                    <span aria-hidden="true">🌰</span>
                    <span>{label}</span>
                </span>
            </TooltipTrigger>
            <TooltipContent side="bottom">오늘 학습 1번 완료하면 +1일</TooltipContent>
        </Tooltip>
    );
}

function NavLinks({ pathname }: { pathname: string }) {
    return (
        <>
            {navItems.map((item) => {
                const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
                return (
                    <Link
                        key={item.href}
                        href={item.href}
                        className={cn(
                            "rounded-lg px-4 py-2 text-sm font-medium transition-colors",
                            isActive ? "text-[var(--color-primary-400)]" : "text-[var(--color-primary-100)] hover:text-[var(--color-primary-300)]",
                        )}
                    >
                        {item.label}
                    </Link>
                );
            })}
        </>
    );
}

export function Header() {
    const pathname = usePathname();
    const router = useRouter();
    const isMobile = useIsMobile();

    const [isMobileMenuOpen, setIsMobileMenuOpen] = useState(false);
    const [isLoginOpen, setIsLoginOpen] = useState(false);
    const [nickname, setNickname] = useState<string | null>(null);
    const [attendanceStreak, setAttendanceStreak] = useState<number | null>(null);
    // P3.15 — placement onboarding dialog
    const [isPlacementDialogOpen, setIsPlacementDialogOpen] = useState(false);

    useEffect(() => {
        if (!isMobile && isMobileMenuOpen) {
            setIsMobileMenuOpen(false);
        }
    }, [isMobile, isMobileMenuOpen]);

    useEffect(() => {
        const params = new URLSearchParams(window.location.search);
        if (params.get("login") === "1") {
            setIsLoginOpen(true);
        }
    }, []);

    /**
     * Track-P — 글로벌 auth-required 이벤트 listener.
     *
     * API client 가 비로그인/세션만료 케이스를 감지하면 이 이벤트를 발행한다.
     * - 로그인 dialog 가 이미 열려 있거나 사용자가 인증 페이지에 있는 경우는 skip
     *   (signup / login 화면에서 중복 알림 방지).
     * - reason 에 따라 toast 메시지 분기 — "로그인이 필요한 기능이에요" /
     *   "세션이 만료됐어요. 다시 로그인해 주세요." (학습자 친화 문구).
     * - toast 중복 발사 방지를 위해 ref 로 throttle (3초).
     */
    const lastAuthToastAtRef = useRef(0);
    useEffect(() => {
        const handler = (event: Event) => {
            const detail = (event as CustomEvent<{ reason?: AuthRequiredReason }>).detail;
            const reason: AuthRequiredReason = detail?.reason ?? "missing";

            // 인증 페이지에 있는 경우는 dialog/toast 무의미 — skip.
            if (pathname.startsWith("/login") || pathname.startsWith("/signup")) {
                return;
            }

            const now = Date.now();
            if (now - lastAuthToastAtRef.current < 3000) {
                // 직전 3초 내 같은 알림 — 중복 노출 방지.
            } else {
                lastAuthToastAtRef.current = now;
                if (reason === "expired") {
                    showWarningToast("세션이 만료됐어요.", "다시 로그인해 주세요.");
                } else {
                    showWarningToast("로그인이 필요한 기능이에요.", "로그인 후 다시 시도해 주세요.");
                }
            }

            setIsLoginOpen(true);
        };

        window.addEventListener(AUTH_REQUIRED_EVENT, handler);
        return () => window.removeEventListener(AUTH_REQUIRED_EVENT, handler);
    }, [pathname]);

    useEffect(() => {
        const syncProfile = async () => {
            const accessToken = getAccessToken();

            if (!accessToken) {
                resetProfileCache();
                setNickname(null);
                setAttendanceStreak(null);
                setIsPlacementDialogOpen(false);
                return;
            }

            const next = await loadProfile(accessToken);
            setNickname(next?.nickname ?? null);
            setAttendanceStreak(next?.attendanceStreak ?? null);

            // P3.15 — placement guard: 진단 미완료 사용자에게 dialog 표시
            if (next && shouldShowPlacementDialog(next.placementCompleted, pathname)) {
                setIsPlacementDialogOpen(true);
            }
        };

        void syncProfile();

        const handleAuthChange = () => {
            resetProfileCache();
            void syncProfile();
        };

        window.addEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
        window.addEventListener("storage", handleAuthChange);

        return () => {
            window.removeEventListener(AUTH_CHANGE_EVENT, handleAuthChange);
            window.removeEventListener("storage", handleAuthChange);
        };
    // pathname 변경 시에도 guard 재평가 (route 이동 후 /onboarding 탈출 시 skip cooldown 확인)
    // eslint-disable-next-line react-hooks/exhaustive-deps
    }, [pathname]);

    const handlePlacementStart = () => {
        setIsPlacementDialogOpen(false);
        router.push("/onboarding/placement");
    };

    const handlePlacementSkip = () => {
        recordPlacementSkip();
        setIsPlacementDialogOpen(false);
    };

    const handleLoginOpenChange = (open: boolean) => {
        setIsLoginOpen(open);

        const params = new URLSearchParams(window.location.search);
        if (!open && params.get("login") === "1") {
            params.delete("login");
            const query = params.toString();
            router.replace(query ? `${pathname}?${query}` : pathname);
        }
    };

    const handleLogout = async () => {
        try {
            await logout();

            showSuccessToast("로그아웃되었습니다.");
        } catch {
            // Clear local auth state even if the server token is already expired.
        }

        clearAuthTokens();
        resetProfileCache();
        setNickname(null);
        setAttendanceStreak(null);
        setIsMobileMenuOpen(false);
        router.push("/");
    };

    const isLoggedIn = Boolean(nickname);

    return (
        <header className="sticky top-0 z-50 w-full border-b border-[var(--color-border)] bg-[var(--color-brown-500)]">
            <div className="mx-auto max-w-6xl px-4">
                <div className={cn("h-14 items-center justify-between", isMobile ? "flex" : "hidden")}>
                    <Link href="/" className="flex items-center gap-2">
                        <span className="text-lg font-bold text-[var(--color-primary-100)]">바른발음</span>
                    </Link>

                    <div className="flex items-center gap-1">
                        {isLoggedIn ? (
                            <Button
                                variant="ghost"
                                size="icon-sm"
                                className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                                aria-label="로그아웃"
                                onClick={handleLogout}
                            >
                                <LogOut className="h-4 w-4" />
                            </Button>
                        ) : (
                            <Button
                                variant="ghost"
                                size="icon-sm"
                                className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                                aria-label="로그인"
                                onClick={() => setIsLoginOpen(true)}
                            >
                                <User className="h-4 w-4" />
                            </Button>
                        )}

                        <Sheet open={isMobile && isMobileMenuOpen} onOpenChange={setIsMobileMenuOpen}>
                            <SheetTrigger asChild>
                                <Button
                                    variant="ghost"
                                    size="icon-sm"
                                    className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                                    aria-label="모바일 메뉴"
                                >
                                    <Menu className="h-5 w-5" />
                                </Button>
                            </SheetTrigger>

                            <SheetContent side="right" className="w-[80vw] border-[var(--color-border)] bg-[var(--color-brown-500)] text-[var(--color-primary-100)]">
                                <SheetHeader className="px-0 pt-10">
                                    <SheetTitle className="text-left text-[var(--color-primary-100)]">메뉴</SheetTitle>
                                </SheetHeader>

                                {nickname ? (
                                    <div className="mt-4 flex flex-col gap-2 px-3">
                                        <SheetClose asChild>
                                            <Link
                                                href="/speech/bookmarks"
                                                title="오답노트"
                                                className="block rounded-lg text-sm font-medium text-[var(--color-primary-300)] transition-colors hover:text-[var(--color-primary-100)]"
                                            >
                                                {nickname}님
                                            </Link>
                                        </SheetClose>
                                        {attendanceStreak !== null && attendanceStreak > 0 && (
                                            <div>
                                                <StreakChip streak={attendanceStreak} />
                                            </div>
                                        )}
                                        <SheetClose asChild>
                                            <Link
                                                href="/mypage"
                                                className="inline-flex items-center gap-2 rounded-lg text-sm font-medium text-[var(--color-primary-300)] transition-colors hover:text-[var(--color-primary-100)]"
                                            >
                                                <LineChart className="h-4 w-4" />
                                                학습 분석 보기
                                            </Link>
                                        </SheetClose>
                                    </div>
                                ) : null}

                                <nav className="mt-4 flex flex-col gap-1">
                                    {navItems.map((item) => {
                                        const isActive = pathname === item.href || pathname.startsWith(`${item.href}/`);
                                        return (
                                            <SheetClose asChild key={item.href}>
                                                <Link
                                                    href={item.href}
                                                    className={cn(
                                                        "block rounded-lg px-3 py-3 text-sm font-medium transition-colors",
                                                        isActive
                                                            ? "bg-[var(--color-brown-400)] text-[var(--color-primary-400)]"
                                                            : "text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)] hover:text-[var(--color-primary-300)]",
                                                    )}
                                                >
                                                    {item.label}
                                                </Link>
                                            </SheetClose>
                                        );
                                    })}
                                </nav>

                                {isLoggedIn ? (
                                    <Button
                                        variant="ghost"
                                        className="mt-6 w-full justify-start text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)] hover:text-[var(--color-primary-300)]"
                                        onClick={handleLogout}
                                    >
                                        <LogOut className="mr-2 h-4 w-4" />
                                        로그아웃
                                    </Button>
                                ) : (
                                    <Button
                                        variant="ghost"
                                        className="mt-6 w-full justify-start text-[var(--color-primary-100)] hover:bg-[var(--color-brown-400)] hover:text-[var(--color-primary-300)]"
                                        onClick={() => {
                                            setIsMobileMenuOpen(false);
                                            setIsLoginOpen(true);
                                        }}
                                    >
                                        <User className="mr-2 h-4 w-4" />
                                        로그인
                                    </Button>
                                )}
                            </SheetContent>
                        </Sheet>
                    </div>
                </div>

                <div className={cn("h-14 items-center grid-cols-[1fr_auto_1fr]", isMobile ? "hidden" : "grid")}>
                    <Link href="/" className="flex items-center gap-2">
                        <span className="text-lg font-bold text-[var(--color-primary-100)]">바른발음</span>
                    </Link>

                    <nav className="flex items-center justify-center gap-1">
                        <NavLinks pathname={pathname} />
                    </nav>

                    {isLoggedIn ? (
                        <div className="flex items-center justify-self-end gap-2">
                            {/* Streak chip — hidden when no streak field or 0일. Mobile은 위쪽 mobile-only 블록에 별도 노출 안 함 */}
                            {attendanceStreak !== null && attendanceStreak > 0 && (
                                <StreakChip streak={attendanceStreak} />
                            )}
                            <Link
                                href="/speech/bookmarks"
                                title="오답노트"
                                className="max-w-32 truncate rounded-lg px-2 py-1 text-sm font-medium text-[var(--color-primary-300)] transition-colors hover:text-[var(--color-primary-100)]"
                            >
                                {nickname}님
                            </Link>
                            <Button
                                asChild
                                variant="ghost"
                                size="icon-sm"
                                className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                                aria-label="학습 분석"
                            >
                                <Link href="/mypage">
                                    <LineChart className="h-4 w-4" />
                                </Link>
                            </Button>
                            <Button
                                variant="ghost"
                                size="sm"
                                className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                                onClick={handleLogout}
                            >
                                <LogOut className="mr-2 h-4 w-4" />
                                로그아웃
                            </Button>
                        </div>
                    ) : (
                        <Button
                            variant="ghost"
                            size="sm"
                            className="justify-self-end text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                            onClick={() => setIsLoginOpen(true)}
                        >
                            <User className="mr-2 h-4 w-4" />
                            로그인
                        </Button>
                    )}
                </div>
            </div>

            <LoginDialog open={isLoginOpen} onOpenChange={handleLoginOpenChange} />

            {/* P3.15 — placement onboarding dialog (로그인 사용자 중 진단 미완료 + skip cooldown 만료) */}
            <Dialog open={isPlacementDialogOpen} onOpenChange={(open) => { if (!open) handlePlacementSkip(); }}>
                <DialogContent className="max-w-sm border-[var(--color-border)] bg-[var(--color-brown-500)] text-[var(--color-primary-100)]">
                    <DialogHeader>
                        <DialogTitle className="text-[var(--color-primary-100)]">맞춤 발음 진단 받기</DialogTitle>
                        <DialogDescription className="text-[var(--color-text-secondary)]">
                            5~7문장을 읽으면 현재 발음 레벨과 약점을 바로 알 수 있어요.
                            진단 결과에 맞는 회화 연습을 추천해 드려요.
                        </DialogDescription>
                    </DialogHeader>
                    <DialogFooter className="flex-col gap-2 sm:flex-col">
                        <Button
                            onClick={handlePlacementStart}
                            className="w-full bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-300)]"
                        >
                            지금 진단 받기
                        </Button>
                        <Button
                            variant="ghost"
                            onClick={handlePlacementSkip}
                            className="w-full text-[var(--color-text-secondary)] hover:bg-[var(--color-brown-400)] hover:text-[var(--color-primary-100)]"
                        >
                            나중에 할게요 (7일 후 다시 알림)
                        </Button>
                    </DialogFooter>
                </DialogContent>
            </Dialog>
        </header>
    );
}
