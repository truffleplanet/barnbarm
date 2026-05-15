"use client";

import { useEffect } from "react";
import { reportFatal } from "@/lib/reporter";

interface GlobalErrorProps {
    error: Error & { digest?: string };
    reset: () => void;
}

/**
 * Next.js App Router — root-level global Error Boundary (LS5).
 * RootLayout 자체에서 터진 에러 캡처 전용. `<html>` 포함 필수.
 */
export default function GlobalError({ error, reset }: GlobalErrorProps) {
    useEffect(() => {
        reportFatal(error, {
            context: "global-error-boundary",
            ...(error.digest ? { digest: error.digest } : {}),
        });
    }, [error]);

    return (
        <html lang="ko">
            <body style={{ margin: 0, fontFamily: "sans-serif", backgroundColor: "#f9fafb" }}>
                <div
                    style={{
                        display: "flex",
                        minHeight: "100vh",
                        flexDirection: "column",
                        alignItems: "center",
                        justifyContent: "center",
                        padding: "16px",
                    }}
                >
                    <div
                        style={{
                            width: "100%",
                            maxWidth: "400px",
                            borderRadius: "16px",
                            border: "1px solid #e5e7eb",
                            backgroundColor: "#fff",
                            padding: "32px",
                            textAlign: "center",
                            boxShadow: "0 1px 4px rgba(0,0,0,0.08)",
                        }}
                    >
                        <h1 style={{ margin: "0 0 8px", fontSize: "20px", fontWeight: 700, color: "#111827" }}>
                            서비스에 문제가 발생했어요
                        </h1>
                        <p style={{ margin: "0 0 24px", fontSize: "14px", color: "#6b7280" }}>
                            잠시 후 다시 시도해 주세요.
                        </p>
                        <button
                            type="button"
                            onClick={reset}
                            style={{
                                borderRadius: "10px",
                                backgroundColor: "#4f46e5",
                                border: "none",
                                padding: "10px 24px",
                                fontSize: "14px",
                                fontWeight: 600,
                                color: "#fff",
                                cursor: "pointer",
                            }}
                        >
                            다시 시도
                        </button>
                    </div>
                </div>
            </body>
        </html>
    );
}
