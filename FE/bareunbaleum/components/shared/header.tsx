"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { LogOut, Menu, User } from "lucide-react";

import { Button } from "@/components/ui/button";
import {
    Sheet,
    SheetClose,
    SheetContent,
    SheetHeader,
    SheetTitle,
    SheetTrigger,
} from "@/components/ui/sheet";
import { useIsMobile } from "@/components/ui/use-mobile";
import { LoginDialog } from "@/features/auth/components/login-dialog";
import { getMyInfo } from "@/features/auth/api/me-api";
import { cn } from "@/lib/utils";

const AUTH_CHANGE_EVENT = "auth-change";

const navItems = [
    { href: "/speech", label: "발음 검색" },
    { href: "/types", label: "발음 유형" },
    { href: "/conversation", label: "실전 회화" },
    { href: "/games", label: "발음 게임" },
];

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
                            isActive
                                ? "text-[var(--color-primary-400)]"
                                : "text-[var(--color-primary-100)] hover:text-[var(--color-primary-300)]",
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

    useEffect(() => {
        const syncNickname = async () => {
            const accessToken = window.localStorage.getItem("accessToken");

            if (!accessToken) {
                setNickname(null);
                return;
            }

            try {
                const response = await getMyInfo();
                setNickname(response.result.nickname);
            } catch {
                setNickname(null);
            }
        };

        void syncNickname();

        window.addEventListener(AUTH_CHANGE_EVENT, syncNickname);
        window.addEventListener("storage", syncNickname);

        return () => {
            window.removeEventListener(AUTH_CHANGE_EVENT, syncNickname);
            window.removeEventListener("storage", syncNickname);
        };
    }, []);

    const handleLoginOpenChange = (open: boolean) => {
        setIsLoginOpen(open);

        const params = new URLSearchParams(window.location.search);
        if (!open && params.get("login") === "1") {
            params.delete("login");
            const query = params.toString();
            router.replace(query ? `${pathname}?${query}` : pathname);
        }
    };

    const handleLogout = () => {
        window.localStorage.removeItem("accessToken");
        window.localStorage.removeItem("refreshToken");
        setNickname(null);
        setIsMobileMenuOpen(false);
        window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));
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

                            <SheetContent
                                side="right"
                                className="w-[80vw] border-[var(--color-border)] bg-[var(--color-brown-500)] text-[var(--color-primary-100)]"
                            >
                                <SheetHeader className="px-0 pt-10">
                                    <SheetTitle className="text-left text-[var(--color-primary-100)]">메뉴</SheetTitle>
                                </SheetHeader>

                                {nickname ? (
                                    <p className="mt-4 px-3 text-sm font-medium text-[var(--color-primary-300)]">
                                        {nickname}님
                                    </p>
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

                <div className={cn("h-14 items-center justify-between", isMobile ? "hidden" : "flex")}>
                    <Link href="/" className="flex items-center gap-2">
                        <span className="text-lg font-bold text-[var(--color-primary-100)]">바른발음</span>
                    </Link>

                    <nav className="flex items-center gap-1">
                        <NavLinks pathname={pathname} />
                    </nav>

                    {isLoggedIn ? (
                        <div className="flex items-center gap-2">
                            <span className="max-w-32 truncate text-sm font-medium text-[var(--color-primary-300)]">
                                {nickname}님
                            </span>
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
                            className="text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)] hover:text-[var(--color-primary-300)]"
                            onClick={() => setIsLoginOpen(true)}
                        >
                            <User className="mr-2 h-4 w-4" />
                            로그인
                        </Button>
                    )}
                </div>
            </div>

            <LoginDialog open={isLoginOpen} onOpenChange={handleLoginOpenChange} />
        </header>
    );
}
