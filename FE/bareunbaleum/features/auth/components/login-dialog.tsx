"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Dialog, DialogContent, DialogDescription, DialogHeader, DialogTitle } from "@/components/ui/dialog";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { Input } from "@/components/ui/input";
import { login } from "@/features/auth/api/login-api";
import { showSuccessToast } from "@/lib/toast";

const AUTH_CHANGE_EVENT = "auth-change";

const loginSchema = z.object({
    email: z.string().email("올바른 이메일을 입력해주세요."),
    password: z.string().min(1, "비밀번호를 입력해주세요."),
    rememberMe: z.boolean().default(false),
});

type LoginFormValues = z.infer<typeof loginSchema>;

type LoginDialogProps = {
    open: boolean;
    onOpenChange: (open: boolean) => void;
};

export function LoginDialog({ open, onOpenChange }: LoginDialogProps) {
    const router = useRouter();
    const [showPassword, setShowPassword] = useState(false);
    const [loginError, setLoginError] = useState<string | null>(null);

    const form = useForm<LoginFormValues>({
        resolver: zodResolver(loginSchema),
        defaultValues: {
            email: "",
            password: "",
            rememberMe: false,
        },
    });

    const onSubmit = async (values: LoginFormValues) => {
        setLoginError(null);

        try {
            const response = await login({
                email: values.email,
                password: values.password,
            });

            localStorage.setItem("accessToken", response.result.accessToken);

            if (response.result.refreshToken) {
                localStorage.setItem("refreshToken", response.result.refreshToken);
            } else {
                localStorage.removeItem("refreshToken");
            }

            window.dispatchEvent(new Event(AUTH_CHANGE_EVENT));

            showSuccessToast("로그인되었습니다.");

            onOpenChange(false);
            router.push("/");
        } catch {
            setLoginError("이메일 또는 비밀번호를 확인해주세요.");
        }
    };

    const isSubmitting = form.formState.isSubmitting;

    return (
        <Dialog open={open} onOpenChange={onOpenChange}>
            <DialogContent className="w-full max-w-2xl border-[var(--color-border)] bg-[var(--color-surface)]">
                <DialogHeader className="pt-4">
                    <DialogTitle className="text-center text-2xl">로그인</DialogTitle>
                    <DialogDescription className="text-center">이메일과 비밀번호를 입력해서 로그인해주세요.</DialogDescription>
                </DialogHeader>

                <Form {...form}>
                    <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6 mt-4" noValidate>
                        <FormField
                            control={form.control}
                            name="email"
                            render={({ field }) => (
                                <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                    <FormLabel htmlFor="login-email" className="pt-3">
                                        이메일 <span className="text-destructive">*</span>
                                    </FormLabel>
                                    <div className="space-y-2">
                                        <FormControl>
                                            <Input {...field} id="login-email" type="email" autoComplete="email" placeholder="example@email.com" className="h-11" disabled={isSubmitting} />
                                        </FormControl>
                                        <FormMessage />
                                    </div>
                                </FormItem>
                            )}
                        />

                        <FormField
                            control={form.control}
                            name="password"
                            render={({ field }) => (
                                <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                    <FormLabel htmlFor="login-password" className="pt-3">
                                        비밀번호 <span className="text-destructive">*</span>
                                    </FormLabel>
                                    <div className="space-y-2">
                                        <FormControl>
                                            <InputGroup className="h-11">
                                                <InputGroupInput
                                                    {...field}
                                                    id="login-password"
                                                    type={showPassword ? "text" : "password"}
                                                    autoComplete="current-password"
                                                    placeholder="비밀번호를 입력해주세요."
                                                    className="h-11"
                                                    disabled={isSubmitting}
                                                />
                                                <InputGroupAddon align="inline-end">
                                                    <InputGroupButton
                                                        size="icon-xs"
                                                        type="button"
                                                        variant="ghost"
                                                        onClick={() => setShowPassword((prev) => !prev)}
                                                        aria-label={showPassword ? "비밀번호 숨기기" : "비밀번호 보기"}
                                                        disabled={isSubmitting}
                                                    >
                                                        {showPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                                                    </InputGroupButton>
                                                </InputGroupAddon>
                                            </InputGroup>
                                        </FormControl>
                                        <FormMessage />
                                    </div>
                                </FormItem>
                            )}
                        />

                        {loginError ? (
                            <p role="alert" aria-live="polite" className="rounded-md border border-destructive/40 bg-destructive/10 px-3 py-2 text-sm text-destructive">
                                {loginError}
                            </p>
                        ) : null}

                        <Button type="submit" className="mt-4 h-11 w-full text-base" disabled={isSubmitting}>
                            {isSubmitting ? "로그인 중..." : "로그인"}
                        </Button>

                        <p className="text-center text-sm text-muted-foreground">
                            아직 계정이 없으신가요?{" "}
                            <Link href="/signup" className="font-medium text-primary hover:underline" onClick={() => onOpenChange(false)}>
                                회원가입
                            </Link>
                        </p>
                    </form>
                </Form>
            </DialogContent>
        </Dialog>
    );
}
