"use client";

import Link from "next/link";
import { usePathname } from "next/navigation";
import { cn } from "@/lib/utils";
import { User } from "lucide-react";
import { Button } from "@/components/ui/button";

const navItems = [
  { href: "/search", label: "발음 검색" },
  { href: "/types", label: "발음 모음" },
  { href: "/conversation", label: "실전 회화" },
  { href: "/games", label: "발음 게임" },
];

export function Header() {
  const pathname = usePathname();

  return (
    <header className="sticky top-0 z-50 w-full border-b border-[var(--color-border)] bg-[var(--color-brown-500)]">
      <div className="mx-auto flex h-14 max-w-6xl items-center justify-between px-4">
        {/* Logo */}
        <Link href="/" className="flex items-center gap-2">
          <span className="text-lg font-bold text-[var(--color-primary-100)]">로고</span>
        </Link>

        {/* Navigation */}
        <nav className="flex items-center gap-1">
          {navItems.map((item) => {
            const isActive = pathname === item.href || pathname.startsWith(item.href + "/");
            return (
              <Link
                key={item.href}
                href={item.href}
                className={cn(
                  "px-4 py-2 text-sm font-medium transition-colors rounded-lg",
                  isActive ? "text-[var(--color-primary-400)]" : "text-[var(--color-primary-100)] hover:text-[var(--color-primary-300)]",
                )}
              >
                {item.label}
              </Link>
            );
          })}
        </nav>

        {/* User area */}
        <Button variant="ghost" size="sm" className="text-[var(--color-primary-100)] hover:text-[var(--color-primary-300)] hover:bg-[var(--color-brown-500)]">
          <User className="h-4 w-4 mr-2" />
          로그인
        </Button>
      </div>
    </header>
  );
}
