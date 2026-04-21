"use client"

import { useState } from "react"
import { Header } from "@/components/shared/header"
import { TypeChip } from "@/features/pronunciation/components/type-chip"
import { PronunciationCard } from "@/features/pronunciation/components/pronunciation-card"
import { Mascot } from "@/components/shared/mascot"
import { RecordButton } from "@/features/pronunciation/components/record-button"
import { SpeakerButton } from "@/features/pronunciation/components/speaker-button"
import { FeedbackMessage } from "@/features/pronunciation/components/feedback-message"
import { Button } from "@/components/ui/button"
import { ArrowLeft, RotateCcw } from "lucide-react"

const pronunciationTypes = [
  { id: "liaison", label: "연음화" },
  { id: "palatalization", label: "구개음화" },
  { id: "liquidization", label: "유음화" },
  { id: "aspiration", label: "격음화" },
]

const exampleWords: Record<string, { word: string; phonetic: string }[]> = {
  liaison: [
    { word: "옷이", phonetic: "오시" },
    { word: "먹어", phonetic: "머거" },
    { word: "있어요", phonetic: "이써요" },
  ],
  palatalization: [
    { word: "같이", phonetic: "가치" },
    { word: "굳이", phonetic: "구지" },
    { word: "해돋이", phonetic: "해도지" },
  ],
  liquidization: [
    { word: "신라", phonetic: "실라" },
    { word: "난로", phonetic: "날로" },
    { word: "연락", phonetic: "열락" },
  ],
  aspiration: [
    { word: "국화", phonetic: "구콰" },
    { word: "맞히다", phonetic: "마치다" },
    { word: "입학", phonetic: "이팍" },
    { word: "잡히다", phonetic: "자피다" },
  ],
}

type ViewState = "types" | "examples" | "practice"

export default function TypesPage() {
  const [view, setView] = useState<ViewState>("types")
  const [selectedType, setSelectedType] = useState<string | null>(null)
  const [selectedWord, setSelectedWord] = useState<{ word: string; phonetic: string } | null>(null)
  const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle")
  const [showFeedback, setShowFeedback] = useState(false)
  const [feedbackType, setFeedbackType] = useState<"success" | "error">("success")

  const handleSelectType = (typeId: string) => {
    setSelectedType(typeId)
    setView("examples")
  }

  const handleSelectWord = (word: { word: string; phonetic: string }) => {
    setSelectedWord(word)
    setView("practice")
    setRecordingState("idle")
    setShowFeedback(false)
  }

  const handleRecord = () => {
    if (recordingState === "idle") {
      setRecordingState("recording")
      setTimeout(() => {
        setRecordingState("complete")
        // Random success/failure for demo
        const isSuccess = Math.random() > 0.5
        setFeedbackType(isSuccess ? "success" : "error")
        setShowFeedback(true)
      }, 2000)
    } else if (recordingState === "recording") {
      setRecordingState("complete")
      const isSuccess = Math.random() > 0.5
      setFeedbackType(isSuccess ? "success" : "error")
      setShowFeedback(true)
    }
  }

  const handleRetry = () => {
    setRecordingState("idle")
    setShowFeedback(false)
  }

  const handleBack = () => {
    if (view === "practice") {
      setView("examples")
      setSelectedWord(null)
      setShowFeedback(false)
      setRecordingState("idle")
    } else if (view === "examples") {
      setView("types")
      setSelectedType(null)
    }
  }

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />
      
      <main className="mx-auto max-w-4xl px-4 py-8">
        {view === "types" && (
          <div className="flex flex-col items-center justify-center min-h-[60vh] gap-8">
            <h1 className="text-2xl font-bold text-[var(--color-text-primary)] text-center text-balance">
              어떤 발음 유형을 연습할까요?
            </h1>
            
            <div className="flex flex-wrap justify-center gap-4">
              {pronunciationTypes.map((type) => (
                <TypeChip
                  key={type.id}
                  label={type.label}
                  isActive={selectedType === type.id}
                  onClick={() => handleSelectType(type.id)}
                />
              ))}
            </div>
          </div>
        )}

        {view === "examples" && selectedType && (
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
                {pronunciationTypes.find(t => t.id === selectedType)?.label}
              </h1>
            </div>

            {/* Type badge */}
            <div className="flex justify-center">
              <span className="px-6 py-3 rounded-xl bg-[var(--color-primary-400)] text-[var(--color-brown-500)] font-bold text-lg">
                {pronunciationTypes.find(t => t.id === selectedType)?.label}
              </span>
            </div>

            {/* Example words */}
            <div className="flex flex-wrap justify-center gap-4 mt-8">
              {exampleWords[selectedType]?.map((item, i) => (
                <button
                  key={i}
                  onClick={() => handleSelectWord(item)}
                  className="px-6 py-4 rounded-xl bg-[var(--color-primary-300)] hover:bg-[var(--color-primary-400)] text-[var(--color-brown-500)] font-medium text-lg transition-colors"
                >
                  {item.word}
                </button>
              ))}
            </div>
          </div>
        )}

        {view === "practice" && selectedWord && (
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
              <h1 className="text-xl font-bold text-[var(--color-text-primary)]">발음 연습</h1>
            </div>

            <div className="flex flex-col items-center gap-8 py-8">
              {/* Word display */}
              <div className="flex items-center gap-4">
                <div className="px-8 py-4 rounded-2xl bg-[var(--color-primary-400)] text-[var(--color-brown-500)]">
                  <span className="text-3xl font-bold">{selectedWord.word}</span>
                </div>
                <span className="text-xl text-[var(--color-text-secondary)]">[{selectedWord.phonetic}]</span>
                <SpeakerButton onClick={() => {}} />
              </div>

              {/* Mascot and feedback */}
              {showFeedback ? (
                <FeedbackMessage
                  type={feedbackType}
                  message={feedbackType === "success" ? "잘하셨어요~!" : "다시 한번 해볼까요?"}
                  details={feedbackType === "error" ? "발음을 천천히 따라해 보세요" : undefined}
                />
              ) : (
                <Mascot 
                  mood={recordingState === "recording" ? "encouraging" : "neutral"} 
                  size="lg" 
                />
              )}

              {/* Record button */}
              <div className="flex flex-col items-center gap-4">
                {showFeedback && feedbackType === "error" ? (
                  <Button 
                    onClick={handleRetry}
                    className="gap-2 bg-[var(--color-primary-400)] hover:bg-[var(--color-primary-500)] text-[var(--color-brown-500)]"
                  >
                    <RotateCcw className="h-4 w-4" />
                    다시 시도
                  </Button>
                ) : !showFeedback && (
                  <>
                    <RecordButton 
                      state={recordingState} 
                      onClick={handleRecord}
                      size="lg"
                    />
                    <p className="text-sm text-[var(--color-text-secondary)]">
                      {recordingState === "recording" ? "녹음 중... (버튼을 눌러 중지)" : "마이크를 눌러 녹음하세요"}
                    </p>
                  </>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
