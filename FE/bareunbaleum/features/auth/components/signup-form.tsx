"use client";

import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { zodResolver } from "@hookform/resolvers/zod";
import { Eye, EyeOff } from "lucide-react";
import { useForm } from "react-hook-form";
import { z } from "zod";

import { AuthShell } from "@/features/auth/components/auth-shell";
import { Button } from "@/components/ui/button";
import { Checkbox } from "@/components/ui/checkbox";
import { Form, FormControl, FormField, FormItem, FormLabel, FormMessage } from "@/components/ui/form";
import { InputGroup, InputGroupAddon, InputGroupButton, InputGroupInput } from "@/components/ui/input-group";
import { Input } from "@/components/ui/input";
import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { signUp } from "@/features/auth/api/signup-api";

const NATIONALITY_OPTIONS = [
    { value: "일본", label: "일본" },
    { value: "중국", label: "중국" },
    { value: "베트남", label: "베트남" },
] as const;

const passwordRule = /^(?=.*[a-z])(?=.*[A-Z])(?=.*\d).{8,}$/;

const signupSchema = z
    .object({
        name: z.string().trim().min(1, "이름을 입력해 주세요.").min(2, "이름은 2자 이상 입력해 주세요."),
        email: z.string().trim().min(1, "이메일을 입력해 주세요.").email("올바른 이메일 형식을 입력해 주세요."),
        nationality: z.enum(["일본", "중국", "베트남"], {
            required_error: "국적을 선택해 주세요.",
        }),
        password: z.string().min(1, "비밀번호를 입력해 주세요.").regex(passwordRule, "비밀번호는 8자 이상이며 대문자, 소문자, 숫자를 포함해야 합니다."),
        confirmPassword: z.string().min(1, "비밀번호 확인을 입력해 주세요."),
        termsOfService: z.boolean().refine((value) => value, {
            message: "이용약관 동의는 필수입니다.",
        }),
        privacyPolicy: z.boolean().refine((value) => value, {
            message: "개인정보 처리방침 동의는 필수입니다.",
        }),
    })
    .refine((values) => values.password === values.confirmPassword, {
        message: "비밀번호가 일치하지 않습니다.",
        path: ["confirmPassword"],
    });

type SignUpFormValues = z.infer<typeof signupSchema>;

async function requestSignUp(values: SignUpFormValues) {
    await signUp({
        email: values.email,
        nickname: values.name,
        password: values.password,
        nationalCode: values.nationality,
    });

    return true;
}

export function SignUpForm() {
    const router = useRouter();
    const [showPassword, setShowPassword] = useState(false);
    const [showConfirmPassword, setShowConfirmPassword] = useState(false);

    const form = useForm<SignUpFormValues>({
        resolver: zodResolver(signupSchema),
        mode: "onChange",
        reValidateMode: "onChange",
        defaultValues: {
            name: "",
            email: "",
            nationality: undefined,
            password: "",
            confirmPassword: "",
            termsOfService: false,
            privacyPolicy: false,
        },
    });

    const onSubmit = async (values: SignUpFormValues) => {
        const success = await requestSignUp(values);
        if (success) {
            router.push("/?login=1");
        }
    };

    const isSubmitting = form.formState.isSubmitting;

    return (
        <AuthShell
            title="회원가입"
            subtitle="필수 정보만 간단히 입력하고 시작해 보세요."
            variant="card"
            hideBrand
            maxWidthClassName="max-w-2xl"
            headerClassName="pt-8"
            scrollContent
            contentClassName="pt-1"
            footer={
                <p>
                    이미 계정이 있으신가요?{" "}
                    <Link href="/signup?login=1" className="font-medium text-primary hover:underline">
                        로그인
                    </Link>
                </p>
            }
        >
            <Form {...form}>
                <form onSubmit={form.handleSubmit(onSubmit)} className="space-y-6" noValidate>
                    <FormField
                        control={form.control}
                        name="name"
                        render={({ field }) => (
                            <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                <FormLabel htmlFor="signup-name" className="pt-3">
                                    이름 <span className="text-destructive">*</span>
                                </FormLabel>
                                <div className="space-y-2">
                                    <FormControl>
                                        <Input {...field} id="signup-name" autoComplete="name" placeholder="이름을 입력해 주세요" className="h-11" disabled={isSubmitting} />
                                    </FormControl>
                                    <FormMessage />
                                </div>
                            </FormItem>
                        )}
                    />

                    <FormField
                        control={form.control}
                        name="email"
                        render={({ field }) => (
                            <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                <FormLabel htmlFor="signup-email" className="pt-3">
                                    이메일 <span className="text-destructive">*</span>
                                </FormLabel>
                                <div className="space-y-2">
                                    <FormControl>
                                        <Input {...field} id="signup-email" type="email" autoComplete="email" placeholder="example@email.com" className="h-11" disabled={isSubmitting} />
                                    </FormControl>
                                    <FormMessage />
                                </div>
                            </FormItem>
                        )}
                    />

                    <FormField
                        control={form.control}
                        name="nationality"
                        render={({ field }) => (
                            <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                <FormLabel className="pt-2">
                                    국적 <span className="text-destructive">*</span>
                                </FormLabel>
                                <div className="space-y-2">
                                    <FormControl>
                                        <RadioGroup value={field.value} onValueChange={field.onChange} className="grid grid-cols-1 gap-2 sm:grid-cols-3" disabled={isSubmitting}>
                                            {NATIONALITY_OPTIONS.map((option) => (
                                                <label key={option.value} className="flex h-11 items-center gap-2 rounded-md px-3">
                                                    <RadioGroupItem value={option.value} id={`nationality-${option.value}`} />
                                                    <span className="text-sm">{option.label}</span>
                                                </label>
                                            ))}
                                        </RadioGroup>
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
                                <FormLabel htmlFor="signup-password" className="pt-3">
                                    비밀번호 <span className="text-destructive">*</span>
                                </FormLabel>
                                <div className="space-y-2">
                                    <FormControl>
                                        <InputGroup className="h-11">
                                            <InputGroupInput
                                                {...field}
                                                id="signup-password"
                                                type={showPassword ? "text" : "password"}
                                                autoComplete="new-password"
                                                placeholder="비밀번호를 입력해 주세요"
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

                    <FormField
                        control={form.control}
                        name="confirmPassword"
                        render={({ field }) => (
                            <FormItem className="grid grid-cols-[7rem_minmax(0,1fr)] items-start gap-x-3 gap-y-2">
                                <FormLabel htmlFor="signup-confirm-password" className="pt-3">
                                    비밀번호 확인 <span className="text-destructive">*</span>
                                </FormLabel>
                                <div className="space-y-2">
                                    <FormControl>
                                        <InputGroup className="h-11">
                                            <InputGroupInput
                                                {...field}
                                                id="signup-confirm-password"
                                                type={showConfirmPassword ? "text" : "password"}
                                                autoComplete="new-password"
                                                placeholder="비밀번호를 다시 입력해 주세요"
                                                className="h-11"
                                                disabled={isSubmitting}
                                            />
                                            <InputGroupAddon align="inline-end">
                                                <InputGroupButton
                                                    size="icon-xs"
                                                    type="button"
                                                    variant="ghost"
                                                    onClick={() => setShowConfirmPassword((prev) => !prev)}
                                                    aria-label={showConfirmPassword ? "비밀번호 숨기기" : "비밀번호 보기"}
                                                    disabled={isSubmitting}
                                                >
                                                    {showConfirmPassword ? <EyeOff className="size-4" /> : <Eye className="size-4" />}
                                                </InputGroupButton>
                                            </InputGroupAddon>
                                        </InputGroup>
                                    </FormControl>
                                    <FormMessage />
                                </div>
                            </FormItem>
                        )}
                    />

                    <div className="space-y-4 border-t border-[var(--color-border)] pt-6">
                        <FormField
                            control={form.control}
                            name="termsOfService"
                            render={({ field }) => (
                                <FormItem>
                                    <div className="flex items-start gap-2">
                                        <FormControl>
                                            <Checkbox
                                                id="signup-terms"
                                                checked={field.value}
                                                onCheckedChange={(checked) => field.onChange(Boolean(checked))}
                                                aria-invalid={form.formState.errors.termsOfService ? "true" : "false"}
                                                disabled={isSubmitting}
                                            />
                                        </FormControl>
                                        <div className="space-y-1">
                                            <FormLabel htmlFor="signup-terms" className="text-sm font-normal leading-5">
                                                이용약관에 동의합니다{" "}
                                                <Link href="/terms" className="font-medium text-primary hover:underline">
                                                    (필수)
                                                </Link>
                                            </FormLabel>
                                            <FormMessage />
                                        </div>
                                    </div>
                                </FormItem>
                            )}
                        />

                        <FormField
                            control={form.control}
                            name="privacyPolicy"
                            render={({ field }) => (
                                <FormItem>
                                    <div className="flex items-start gap-2">
                                        <FormControl>
                                            <Checkbox
                                                id="signup-privacy"
                                                checked={field.value}
                                                onCheckedChange={(checked) => field.onChange(Boolean(checked))}
                                                aria-invalid={form.formState.errors.privacyPolicy ? "true" : "false"}
                                                disabled={isSubmitting}
                                            />
                                        </FormControl>
                                        <div className="space-y-1">
                                            <FormLabel htmlFor="signup-privacy" className="text-sm font-normal leading-5">
                                                개인정보 처리방침에 동의합니다{" "}
                                                <Link href="/privacy" className="font-medium text-primary hover:underline">
                                                    (필수)
                                                </Link>
                                            </FormLabel>
                                            <FormMessage />
                                        </div>
                                    </div>
                                </FormItem>
                            )}
                        />
                    </div>

                    <Button type="submit" className="h-11 w-full text-base" disabled={isSubmitting}>
                        {isSubmitting ? "가입 진행 중..." : "회원가입"}
                    </Button>
                </form>
            </Form>
        </AuthShell>
    );
}
