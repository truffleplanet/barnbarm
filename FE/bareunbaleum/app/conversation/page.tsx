"use client"

import { useState } from "react"
import { Header } from "@/components/shared/header"
import { SituationCard } from "@/features/conversation/components/situation-card"
import { PronunciationCard } from "@/features/pronunciation/components/pronunciation-card"
import { Mascot } from "@/components/shared/mascot"
import { RecordButton } from "@/features/pronunciation/components/record-button"
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button"
import { ProgressBar } from "@/features/pronunciation/components/progress-bar"
import { FeedbackMessage } from "@/features/pronunciation/components/feedback-message"
import { Button } from "@/components/ui/button"
import { ArrowLeft, RotateCcw, Lightbulb, ChevronRight } from "lucide-react"

const situations = [
  { id: "greeting", label: "인사하기", icon: "👋" },
  { id: "restaurant", label: "식당", icon: "🍽️" },
  { id: "smalltalk", label: "첫만남 스몰토크", icon: "💬" },
  { id: "travel", label: "여행지 물어보기", icon: "✈️" },
]

const situationSentences: Record<string, { sentence: string; phonetic: string }[]> = {
  greeting: [
    { sentence: "안녕하세요", phonetic: "안녕하세요" },
    { sentence: "처음 뵙겠습니다", phonetic: "처음 뵙게습니다" },
    { sentence: "만나서 반갑습니다", phonetic: "만나서 반갑씀니다" },
  ],
  restaurant: [
    { sentence: "밑반찬 좀 더 주세요", phonetic: "밋반찬 좀 더 주세요" },
    { sentence: "숟가락이랑 젓가락 어디에 있나요?", phonetic: "숟까라기랑 젓까락 어디에 인나요" },
    { sentence: "국밥에 다대기 넣으니까 국물이 끝내줘요", phonetic: "국빠베 다대기 너으니까 궁무리 끈내줘요" },
  ],
  smalltalk: [
    { sentence: "어디에서 오셨어요?", phonetic: "어디에서 오셔써요" },
    { sentence: "한국어 공부 얼마나 하셨어요?", phonetic: "한구거 공부 얼마나 하셔써요" },
  ],
  travel: [
    { sentence: "이 근처에 지하철역이 어디에요?", phonetic: "이 근처에 지하철려기 어디에요" },
    { sentence: "명동까지 얼마나 걸려요?", phonetic: "명동까지 얼마나 걸려요" },
  ],
}

type ViewState = "situations" | "sentences" | "practice"

export default function ConversationPage() {
  const [view, setView] = useState<ViewState>("situations")
  const [selectedSituation, setSelectedSituation] = useState<string | null>(null)
  const [selectedSentence, setSelectedSentence] = useState<{ sentence: string; phonetic: string } | null>(null)
  const [currentIndex, setCurrentIndex] = useState(0)
  const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle")
  const [showFeedback, setShowFeedback] = useState(false)
  const [feedbackType, setFeedbackType] = useState<"success" | "error">("success")
  const [showHint, setShowHint] = useState(false)

  const handleSelectSituation = (situationId: string) => {
    setSelectedSituation(situationId)
    setView("sentences")
  }

  const handleSelectSentence = (sentence: { sentence: string; phonetic: string }, index: number) => {
    setSelectedSentence(sentence)
    setCurrentIndex(index)
    setView("practice")
    setRecordingState("idle")
    setShowFeedback(false)
    setShowHint(false)
  }

  const handleRecord = () => {
    if (recordingState === "idle") {
      setRecordingState("recording")
      setTimeout(() => {
        setRecordingState("complete")
        const isSuccess = Math.random() > 0.4
        setFeedbackType(isSuccess ? "success" : "error")
        setShowFeedback(true)
      }, 2000)
    } else if (recordingState === "recording") {
      setRecordingState("complete")
      const isSuccess = Math.random() > 0.4
      setFeedbackType(isSuccess ? "success" : "error")
      setShowFeedback(true)
    }
  }

  const handleRetry = () => {
    setRecordingState("idle")
    setShowFeedback(false)
    setShowHint(false)
  }

  const handleNext = () => {
    if (selectedSituation) {
      const sentences = situationSentences[selectedSituation]
      if (currentIndex < sentences.length - 1) {
        handleSelectSentence(sentences[currentIndex + 1], currentIndex + 1)
      }
    }
  }

  const handleBack = () => {
    if (view === "practice") {
      setView("sentences")
      setSelectedSentence(null)
      setShowFeedback(false)
      setRecordingState("idle")
      setShowHint(false)
    } else if (view === "sentences") {
      setView("situations")
      setSelectedSituation(null)
    }
  }

  const totalSentences = selectedSituation ? situationSentences[selectedSituation]?.length || 0 : 0

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />
      
      <main className="mx-auto max-w-4xl px-4 py-8">
        {view === "situations" && (
          <div className="space-y-6">
            <h1 className="text-2xl font-bold text-[var(--color-text-primary)] text-center">
              상황 선택
            </h1>
            
            <div className="max-w-md mx-auto space-y-3">
              {situations.map((situation) => (
                <SituationCard
                  key={situation.id}
                  title={situation.label}
                  isSelected={selectedSituation === situation.id}
                  onClick={() => handleSelectSituation(situation.id)}
                />
              ))}
            </div>
          </div>
        )}

        {view === "sentences" && selectedSituation && (
          <div className="space-y-6">
            <div className="flex items-center gap-4">
              <Button 
                variant="ghost" 
                size="icon" 
                onClick={handleBack}
                className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
              >
                <ArrowLeft className="h-5 w-5" />
              </Button>
              <h1 className="text-xl font-bold text-[var(--color-text-primary)]">
                {situations.find(s => s.id === selectedSituation)?.label}
              </h1>
            </div>

            <div className="max-w-md mx-auto space-y-3">
              {situationSentences[selectedSituation]?.map((item, i) => (
                <button
                  key={i}
                  onClick={() => handleSelectSentence(item, i)}
                  className="w-full p-4 rounded-xl bg-[var(--color-surface)] border border-[var(--color-border)] text-left hover:bg-[var(--color-primary-100)] hover:border-[var(--color-primary-300)] transition-colors group"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[var(--color-text-primary)]">{item.sentence}</span>
                    <ChevronRight className="h-5 w-5 text-[var(--color-text-secondary)] group-hover:text-[var(--color-primary-500)]" />
                  </div>
                </button>
              ))}
            </div>
          </div>
        )}

        {view === "practice" && selectedSentence && (
          <div className="space-y-6">
            <div className="flex items-center gap-4">
              <Button 
                variant="ghost" 
                size="icon" 
                onClick={handleBack}
                className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
              >
                <ArrowLeft className="h-5 w-5" />
              </Button>
              <div className="flex-1">
                <ProgressBar current={currentIndex + 1} total={totalSentences} />
              </div>
            </div>

            <div className="flex flex-col items-center gap-6 py-4">
              {/* Sentence display */}
              <div className="text-center">
                <h2 className="text-2xl font-bold text-[var(--color-text-primary)] mb-2">
                  {selectedSentence.sentence}
                </h2>
                <div className="flex items-center justify-center gap-2">
                  <span className="text-[var(--color-text-secondary)]">[{selectedSentence.phonetic}]</span>
                  <SpeakerButton onClick={() => {}} />
                </div>
              </div>

              {/* Mascot */}
              <Mascot 
                mood={showFeedback ? (feedbackType === "success" ? "happy" : "sad") : (recordingState === "recording" ? "encouraging" : "neutral")} 
                size="lg" 
              />

              {/* Feedback or recording */}
              {showFeedback ? (
                <div className="w-full max-w-md space-y-4">
                  <FeedbackMessage
                    type={feedbackType}
                    message={feedbackType === "success" ? "잘하셨어요~!" : "다시 한번 해볼까요?"}
                  />

                  {feedbackType === "error" && (
                    <>
                      <Button
                        variant="outline"
                        onClick={() => setShowHint(!showHint)}
                        className="w-full gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                      >
                        <Lightbulb className="h-4 w-4" />
                        힌트보기
                      </Button>

                      {showHint && (
                        <div className="p-4 rounded-xl bg-[var(--color-primary-200)] space-y-2">
                          <p className="text-sm font-medium text-[var(--color-brown-400)]">💡 발음 팁</p>
                          <p className="text-sm text-[var(--color-text-secondary)]">
                            이 문장의 발음은 [{selectedSentence.phonetic}]입니다. 
                            천천히 따라해 보세요!
                          </p>
                        </div>
                      )}
                    </>
                  )}

                  <div className="flex gap-3">
                    <Button 
                      onClick={handleRetry}
                      variant="outline"
                      className="flex-1 gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                    >
                      <RotateCcw className="h-4 w-4" />
                      다시 시도
                    </Button>
                    {feedbackType === "success" && currentIndex < totalSentences - 1 && (
                      <Button 
                        onClick={handleNext}
                        className="flex-1 gap-2 bg-[var(--color-primary-400)] hover:bg-[var(--color-primary-500)] text-[var(--color-brown-500)]"
                      >
                        다음 문장
                        <ChevronRight className="h-4 w-4" />
                      </Button>
                    )}
                  </div>
                </div>
              ) : (
                <div className="flex flex-col items-center gap-4">
                  <RecordButton 
                    state={recordingState} 
                    onClick={handleRecord}
                    size="lg"
                  />
                  <p className="text-sm text-[var(--color-text-secondary)]">
                    {recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 녹음하세요"}
                  </p>
                </div>
              )}
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
