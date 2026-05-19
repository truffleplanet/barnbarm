"use client";

import { Volume2 } from "lucide-react";

import { RadioGroup, RadioGroupItem } from "@/components/ui/radio-group";
import { useVoice, type VoiceOption } from "@/lib/tts/voice-context";
import { useTTS } from "@/lib/tts/provider";
import { cn } from "@/lib/utils";

const PREVIEW_TEXT = "안녕하세요. 바른발음 가이드입니다.";

/**
 * P3 — 마이페이지에 노출되는 TTS 음색 선택 카드.
 * 선택은 localStorage에 영구 저장되며, 전체 TTS provider에 자동 반영됩니다.
 */
export function VoiceSelectorCard() {
  const { voiceId, setVoiceId, voiceOptions } = useVoice();
  const tts = useTTS();

  const handlePreview = (option: VoiceOption) => {
    // Select voice first, then preview. The engine will reload on next speak
    // if the voice changed (handled in useSupertonicTTS).
    setVoiceId(option.id);
    void tts.speak(PREVIEW_TEXT);
  };

  return (
    <section
      className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-5 shadow-[0_10px_24px_rgba(91,58,41,0.05)] sm:p-6"
      aria-labelledby="voice-selector-heading"
    >
      <header className="mb-4 flex items-start gap-3">
        <span className="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[var(--color-primary-100)] text-[var(--color-brown-500)]">
          <Volume2 className="h-4 w-4" />
        </span>
        <div className="flex-1">
          <h2
            id="voice-selector-heading"
            className="text-base font-semibold text-[var(--color-text-primary)] sm:text-lg"
          >
            가이드 음색 설정
          </h2>
          <p className="mt-1 text-xs leading-5 text-[var(--color-text-secondary)] sm:text-sm">
            발음 가이드 듣기에 사용할 목소리를 선택하세요.
          </p>
        </div>
      </header>

      <RadioGroup
        value={voiceId}
        onValueChange={setVoiceId}
        className="grid gap-3 sm:grid-cols-2"
        aria-label="TTS 음색 선택"
      >
        {voiceOptions.map((option) => {
          const isSelected = option.id === voiceId;
          return (
            <label
              key={option.id}
              htmlFor={`voice-${option.id}`}
              className={cn(
                "flex cursor-pointer items-start gap-3 rounded-xl border p-4 transition-colors",
                isSelected
                  ? "border-[var(--color-brown-400)] bg-[var(--color-primary-100)]"
                  : "border-[var(--color-border)] bg-white hover:bg-[var(--color-primary-100)]/50",
              )}
            >
              <RadioGroupItem
                id={`voice-${option.id}`}
                value={option.id}
                className="mt-0.5 shrink-0 border-[var(--color-brown-300)] text-[var(--color-brown-500)]"
              />
              <div className="min-w-0 flex-1">
                <p
                  className={cn(
                    "text-sm font-semibold",
                    isSelected
                      ? "text-[var(--color-brown-500)]"
                      : "text-[var(--color-text-primary)]",
                  )}
                >
                  {option.label}
                </p>
                <p className="mt-0.5 text-xs leading-5 text-[var(--color-text-secondary)]">
                  {option.description}
                </p>
                <button
                  type="button"
                  onClick={(e) => {
                    e.preventDefault();
                    handlePreview(option);
                  }}
                  disabled={tts.isLoading}
                  className={cn(
                    "mt-2 inline-flex items-center gap-1 rounded-full px-2.5 py-1 text-[11px] font-medium transition-colors",
                    isSelected
                      ? "bg-[var(--color-brown-400)] text-[var(--color-primary-100)] hover:bg-[var(--color-brown-500)]"
                      : "bg-[var(--color-primary-200)] text-[var(--color-text-primary)] hover:bg-[var(--color-brown-200)]",
                    "disabled:cursor-not-allowed disabled:opacity-50",
                  )}
                  aria-label={`${option.label} 미리 듣기`}
                >
                  <Volume2 className="h-3 w-3" />
                  미리 듣기
                </button>
              </div>
            </label>
          );
        })}
      </RadioGroup>

      {tts.isLoading && (
        <p className="mt-3 text-xs text-[var(--color-text-secondary)]">
          음성 모델을 불러오는 중이에요...{" "}
          {tts.loadProgress !== null && `(${Math.round(tts.loadProgress * 100)}%)`}
        </p>
      )}
    </section>
  );
}
