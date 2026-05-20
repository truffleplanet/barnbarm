"use client";

import { useState, type FormEvent } from "react";
import { ArrowUp } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

interface SearchInputProps {
    onSubmit: (text: string) => void;
    placeholder?: string;
    className?: string;
}

export function SearchInput({ onSubmit, placeholder = "정확한 발음을 확인해보세요!", className }: SearchInputProps) {
    const [value, setValue] = useState("");

    const handleSubmit = (e: FormEvent) => {
        e.preventDefault();
        if (value.trim()) {
            onSubmit(value.trim());
            setValue("");
        }
    };

    return (
        <form onSubmit={handleSubmit} className={cn("w-full max-w-xl", className)}>
            <div className="relative flex items-center rounded-4xl border-2 border-[var(--color-primary-400)] bg-[var(--color-surface)] shadow-sm">
                <input
                    type="text"
                    maxLength={300}
                    value={value}
                    onChange={(e) => setValue(e.target.value)}
                    placeholder={placeholder}
                    className="font-pretendard flex-1 bg-transparent px-5 py-4 text-lg font-bold text-[var(--color-text-primary)] placeholder:text-[var(--color-text-secondary)] focus:outline-none"
                />
                <Button type="submit" size="icon" className="absolute right-3 h-10 w-10 rounded-full bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                    <ArrowUp className="h-5 w-5" />
                </Button>
            </div>
        </form>
    );
}
