import type { Metadata } from "next";
import { Noto_Sans_KR } from "next/font/google";
import { Analytics } from "@vercel/analytics/next";
import { Toaster } from "@/components/ui/sonner";
import { TTSProvider } from "@/lib/tts/provider";
import { VoiceProvider } from "@/lib/tts/voice-context";
import "./globals.css";

const notoSansKr = Noto_Sans_KR({
    subsets: ["latin"],
    weight: ["400", "500", "600", "700"],
    variable: "--font-noto-sans-kr",
});

export const metadata: Metadata = {
    title: "바른발음",
    description: "외국인을 위한 한국어 발음 학습 서비스",
    generator: "v0.app",
    icons: {
        icon: "/mascot/%EB%B0%A4%ED%86%A8.png",
        apple: "/mascot/%EB%B0%A4%ED%86%A8.png",
    },
};

export default function RootLayout({
    children,
}: Readonly<{
    children: React.ReactNode;
}>) {
    return (
        <html lang="ko" className="bg-[var(--color-bg)]">
            <body className={`${notoSansKr.variable} font-sans antialiased`}>
                <VoiceProvider>
                    <TTSProvider>
                        {children}
                        <Toaster />
                    </TTSProvider>
                </VoiceProvider>
                {process.env.NODE_ENV === "production" && <Analytics />}
            </body>
        </html>
    );
}
