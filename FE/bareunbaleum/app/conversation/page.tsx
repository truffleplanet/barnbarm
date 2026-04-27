"use client"

import { useMemo, useState } from "react"
import { ArrowLeft, ChevronRight, Lightbulb, RotateCcw } from "lucide-react"

import { Header } from "@/components/shared/header"
import { Mascot } from "@/components/shared/mascot"
import { Button } from "@/components/ui/button"
import { ProgressBar } from "@/features/pronunciation/components/progress-bar"
import { RecordButton } from "@/features/pronunciation/components/record-button"
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button"

const situations = [
  { id: "greeting", label: "인사하기" },
  { id: "restaurant", label: "식당" },
  { id: "smalltalk", label: "첫만남 스몰토크" },
] as const

type PracticeStep = {
  sentence: string
  phonetic: string
}

type SentenceItem = {
  sentence: string
  phonetic: string
  steps?: PracticeStep[]
}

const situationSentences: Record<string, SentenceItem[]> = {
  greeting: [
    { sentence: "안녕하세요", phonetic: "안녕하세요" },
    { sentence: "처음 뵙겠습니다", phonetic: "처음 뵙껟습니다" },
    { sentence: "만나서 반갑습니다", phonetic: "만나서 반갑씀니다" },
  ],
  restaurant: [
    { sentence: "밑반찬 좀 더 주세요", phonetic: "믿반찬 좀 더 주세요" },
    {
      sentence: "숟가락이랑 젓가락 어디에 있나요?",
      phonetic: "숟까라기랑 젇까락 어디에 인나요",
      steps: [
        { sentence: "숟가락이랑", phonetic: "숟까라기랑" },
        { sentence: "젓가락", phonetic: "젇까락" },
        { sentence: "어디에", phonetic: "어디에" },
        { sentence: "있나요?", phonetic: "인나요" },
        { sentence: "숟가락이랑 젓가락 어디에 있나요?", phonetic: "숟까라기랑 젇까락 어디에 인나요" },
      ],
    },
    { sentence: "국밥에 다대기 넣으니까 국물이 끝내줘요", phonetic: "국빠베 다대기 너으니까 궁무리 끈내줘요" },
  ],
  smalltalk: [
    { sentence: "어디에서 오셨어요?", phonetic: "어디에서 오셔써요" },
    { sentence: "한국어 공부 얼마나 하셨어요?", phonetic: "한구거 공부 얼마나 하셔써요" },
  ],
}

type ViewState = "situations" | "sentences" | "practice"

export default function ConversationPage() {
  const [view, setView] = useState<ViewState>("situations")
  const [selectedSituation, setSelectedSituation] = useState<string | null>(null)
  const [selectedSentence, setSelectedSentence] = useState<SentenceItem | null>(null)
  const [currentPracticeIndex, setCurrentPracticeIndex] = useState(0)
  const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle")
  const [showFeedback, setShowFeedback] = useState(false)
  const [feedbackType, setFeedbackType] = useState<"success" | "error">("success")
  const [showHint, setShowHint] = useState(false)

  const practiceItems = useMemo(() => {
    if (!selectedSentence) return []
    return selectedSentence.steps ?? [{ sentence: selectedSentence.sentence, phonetic: selectedSentence.phonetic }]
  }, [selectedSentence])

  const currentPracticeItem = practiceItems[currentPracticeIndex] ?? null
  const selectedSituationLabel = situations.find((situation) => situation.id === selectedSituation)?.label

  const resetPracticeUi = () => {
    setRecordingState("idle")
    setShowFeedback(false)
    setFeedbackType("success")
    setShowHint(false)
  }

  const playPronunciation = (text: string) => {
    if (typeof window === "undefined" || !("speechSynthesis" in window)) return
    window.speechSynthesis.cancel()
    const utterance = new SpeechSynthesisUtterance(text)
    utterance.lang = "ko-KR"
    utterance.rate = 0.85
    window.speechSynthesis.speak(utterance)
  }

  const handleSelectSituation = (situationId: string) => {
    setSelectedSituation(situationId)
    setSelectedSentence(null)
    setCurrentPracticeIndex(0)
    resetPracticeUi()
    setView("sentences")
  }

  const handleSelectSentence = (sentence: SentenceItem) => {
    setSelectedSentence(sentence)
    setCurrentPracticeIndex(0)
    resetPracticeUi()
    setView("practice")
  }

  const handleRecord = () => {
    if (recordingState === "idle") {
      setRecordingState("recording")
      window.setTimeout(() => {
        setRecordingState("complete")
        const isSuccess = Math.random() > 0.4
        setFeedbackType(isSuccess ? "success" : "error")
        setShowFeedback(true)
      }, 2000)
      return
    }

    if (recordingState === "recording") {
      setRecordingState("complete")
      const isSuccess = Math.random() > 0.4
      setFeedbackType(isSuccess ? "success" : "error")
      setShowFeedback(true)
    }
  }

  const handleRetry = () => {
    resetPracticeUi()
  }

  const handlePrevious = () => {
    if (currentPracticeIndex === 0) return
    setCurrentPracticeIndex((prev) => prev - 1)
    resetPracticeUi()
  }

  const handleNext = () => {
    if (currentPracticeIndex < practiceItems.length - 1) {
      setCurrentPracticeIndex((prev) => prev + 1)
      resetPracticeUi()
      return
    }

    setView("sentences")
    setSelectedSentence(null)
    setCurrentPracticeIndex(0)
    resetPracticeUi()
  }

  const handleBack = () => {
    if (view === "practice") {
      setView("sentences")
      setSelectedSentence(null)
      setCurrentPracticeIndex(0)
      resetPracticeUi()
      return
    }

    if (view === "sentences") {
      setView("situations")
      setSelectedSituation(null)
      setSelectedSentence(null)
      setCurrentPracticeIndex(0)
      resetPracticeUi()
    }
  }

  const feedbackMessage = feedbackType === "success" ? "참 잘했어요~!" : "다시 해볼까요?"
  const spokenText = feedbackType === "success" ? currentPracticeItem?.sentence ?? "" : `${currentPracticeItem?.sentence ?? ""} (연습 중)`
  const analysisTitle = feedbackType === "success" ? "분석 완료" : "재연습 권장"
  const analysisDescription =
    feedbackType === "success"
      ? `[${currentPracticeItem?.phonetic ?? ""}] 발음이 자연스럽게 들렸어요. 지금 흐름을 유지하면서 다음 순서로 넘어가 보세요.`
      : `[${currentPracticeItem?.phonetic ?? ""}] 발음을 기준으로 조금 더 또렷하게 말해 보세요. 끊어 읽는 위치와 말의 리듬을 맞추면 더 좋아집니다.`

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto max-w-6xl px-4 py-8">
        {view === "situations" && (
          <section className="mx-auto max-w-md space-y-6 py-6">
            <h1 className="text-center text-2xl font-bold text-[var(--color-text-primary)]">상황 선택</h1>

            <div className="space-y-3">
              {situations.map((situation) => (
                <button
                  key={situation.id}
                  type="button"
                  onClick={() => handleSelectSituation(situation.id)}
                  className="flex w-full items-center justify-between rounded-xl border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4 text-left transition-colors hover:border-[var(--color-primary-300)] hover:bg-[var(--color-primary-100)]"
                >
                  <span className="font-medium text-[var(--color-text-primary)]">{situation.label}</span>
                  <ChevronRight className="h-5 w-5 text-[var(--color-brown-400)]" />
                </button>
              ))}
            </div>
          </section>
        )}

        {view === "sentences" && selectedSituation && (
          <section className="mx-auto max-w-5xl space-y-4 py-4">
            <div className="flex items-center gap-3">
              <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                <ArrowLeft className="h-5 w-5" />
              </Button>
              <h1 className="text-2xl font-bold text-[var(--color-text-primary)]">{selectedSituationLabel}</h1>
            </div>

            <div className="rounded-[30px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
              <div className="space-y-4">
                {situationSentences[selectedSituation]?.map((item) => (
                  <button
                    key={item.sentence}
                    type="button"
                    onClick={() => handleSelectSentence(item)}
                    className="group w-full rounded-[24px] border border-[var(--color-border)] bg-[var(--color-primary-100)] px-5 py-5 text-left transition-colors hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-200)]"
                  >
                    <div className="flex items-center justify-between gap-4">
                      <p className="text-lg font-bold text-[var(--color-text-primary)]">{item.sentence}</p>
                      <ChevronRight className="h-5 w-5 shrink-0 text-[var(--color-brown-400)]" />
                    </div>
                  </button>
                ))}
              </div>
            </div>
          </section>
        )}

        {view === "practice" && selectedSentence && currentPracticeItem && (
          <section className="mx-auto max-w-5xl space-y-6 py-6">
            <div className="flex items-center gap-3">
              <Button variant="ghost" size="icon" onClick={handleBack} className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]">
                <ArrowLeft className="h-5 w-5" />
              </Button>
              <div>
                <h1 className="text-xl font-bold text-[var(--color-text-primary)]">실전 회화 발음 연습</h1>
                <p className="text-sm text-[var(--color-text-secondary)]">{selectedSituationLabel}</p>
              </div>
            </div>

            <div className="space-y-2">
              <ProgressBar current={currentPracticeIndex + 1} total={practiceItems.length} />
            </div>

            <div className="rounded-[20px] bg-[var(--color-border)] px-6 py-6 text-center">
              <p className="text-sm font-medium text-[var(--color-text-secondary)]">{selectedSentence.sentence}</p>
              <p className="mt-2 text-3xl font-bold text-[var(--color-text-primary)]">{currentPracticeItem.sentence}</p>
              <p className="mt-2 text-2xl font-bold text-[var(--color-text-primary)]">[{currentPracticeItem.phonetic}]</p>
            </div>

            <div className="grid min-h-[360px] gap-4 md:grid-cols-[0.85fr_1.15fr]">
              <div className="flex flex-col items-center rounded-[28px] bg-[var(--color-primary-100)] px-8 py-8">
                {showFeedback ? (
                  <>
                    <div className="relative rounded-[10px] bg-[var(--color-border)] px-8 py-4 text-center text-xl font-bold text-[var(--color-text-primary)]">
                      {feedbackMessage}
                      <div className="absolute left-1/2 top-full h-0 w-0 -translate-x-1/2 border-x-[18px] border-t-[22px] border-x-transparent border-t-[var(--color-border)]" />
                    </div>
                    <Mascot mood={feedbackType === "success" ? "happy" : "sad"} size="lg" className="mt-10 scale-[1.15]" />
                  </>
                ) : (
                  <>
                    <Mascot mood="encouraging" size="lg" className="mt-8 scale-[1.15]" />
                    <div className="mt-8 flex flex-col items-center gap-3">
                      <SpeakerButton
                        onClick={() => playPronunciation(currentPracticeItem.sentence)}
                        className="h-14 w-14 bg-[var(--color-brown-100)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-200)]"
                      />
                      <p className="text-sm font-medium text-[var(--color-text-secondary)]">먼저 듣고 따라 말해 보세요</p>
                    </div>
                  </>
                )}
              </div>

              <div className="rounded-[28px] border border-[#efc8aa] bg-white p-5 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                {showFeedback ? (
                  <div className="flex h-full flex-col gap-4">
                    <div className="flex items-start gap-4">
                      <div className="flex h-14 w-14 items-center justify-center rounded-full border-4 border-[var(--color-brown-300)] text-[var(--color-brown-400)]">
                        <span className="text-2xl font-bold">✓</span>
                      </div>
                      <div>
                        <p className="text-sm font-medium text-[#de8f66]">내 발음 분석 결과</p>
                        <p className="text-sm text-[var(--color-text-secondary)]">{analysisTitle}</p>
                      </div>
                    </div>

                    <div className="rounded-[24px] bg-[#faf4e6] px-6 py-5">
                      <p className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음:</p>
                      <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{spokenText}</p>
                    </div>

                    <div className="rounded-[24px] border-l-4 border-[#f7c24f] bg-[#faf4e6] px-6 py-5">
                      <div className="flex flex-wrap items-center gap-2 text-xl font-bold">
                        <span className={feedbackType === "success" ? "text-[#ff6f6f]" : "text-[var(--color-text-primary)]"}>{spokenText}</span>
                        <span className="text-[var(--color-text-secondary)]">→</span>
                        <span className="text-[#67c97b]">{currentPracticeItem.sentence}</span>
                      </div>
                      <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">{analysisDescription}</p>

                      {feedbackType === "error" && (
                        <div className="mt-5">
                          <Button
                            variant="outline"
                            onClick={() => setShowHint((prev) => !prev)}
                            className="gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                          >
                            <Lightbulb className="h-4 w-4" />
                            힌트보기
                          </Button>

                          {showHint && (
                            <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">
                              [{currentPracticeItem.phonetic}] 발음을 기준으로 또박또박 읽은 뒤, 문장을 한 번에 자연스럽게 이어서 말해 보세요.
                            </p>
                          )}
                        </div>
                      )}
                    </div>

                    <div className="mt-auto flex gap-2">
                      <Button
                        onClick={handlePrevious}
                        variant="outline"
                        disabled={currentPracticeIndex === 0}
                        className="flex-1 gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)] disabled:cursor-not-allowed disabled:opacity-50"
                      >
                        <ArrowLeft className="h-4 w-4" />
                        이전 순서
                      </Button>
                      <Button
                        onClick={handleRetry}
                        variant="outline"
                        className="flex-1 gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                      >
                        <RotateCcw className="h-4 w-4" />
                        다시 시도
                      </Button>
                      <Button onClick={handleNext} className="flex-1 gap-2 bg-[#ef966f] text-white hover:bg-[#e7855c]">
                        {currentPracticeIndex < practiceItems.length - 1 ? "다음 순서" : "문장 선택으로"}
                        <ChevronRight className="h-4 w-4" />
                      </Button>
                    </div>
                  </div>
                ) : (
                  <div className="flex h-full flex-col items-center justify-center rounded-[24px] px-6 py-3 text-center">
                    <p className="mb-6 text-[var(--color-text-secondary)]">녹음 버튼을 눌러 직접 발음해 보세요</p>
                    <RecordButton
                      state={recordingState}
                      onClick={handleRecord}
                      size="lg"
                      className="h-24 w-24 rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-300)]"
                    />
                    <p className="mt-6 text-sm text-[var(--color-text-secondary)]">
                      {recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 녹음하세요"}
                    </p>
                  </div>
                )}
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
