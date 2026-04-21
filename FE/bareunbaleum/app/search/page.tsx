"use client"

import { useState } from "react"
import { Header } from "@/components/header"
import { SearchInput } from "@/components/search-input"
import { Mascot } from "@/components/mascot"
import { RecordButton } from "@/components/record-button"
import { SpeakerButton } from "@/components/speaker-button"
import { AnalysisResult } from "@/components/analysis-result"
import { Button } from "@/components/ui/button"
import { ArrowLeft, Save } from "lucide-react"

type ViewState = "search" | "result" | "recording"

export default function SearchPage() {
  const [view, setView] = useState<ViewState>("search")
  const [searchText, setSearchText] = useState("")
  const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle")
  const [hasRecorded, setHasRecorded] = useState(false)

  const handleSearch = (text: string) => {
    setSearchText(text)
    setView("result")
  }

  const handleRecord = () => {
    if (recordingState === "idle") {
      setRecordingState("recording")
      // Simulate recording for 2 seconds
      setTimeout(() => {
        setRecordingState("complete")
        setHasRecorded(true)
      }, 2000)
    } else if (recordingState === "recording") {
      setRecordingState("complete")
      setHasRecorded(true)
    } else {
      setRecordingState("idle")
    }
  }

  const handleBack = () => {
    setView("search")
    setSearchText("")
    setRecordingState("idle")
    setHasRecorded(false)
  }

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />
      
      <main className="mx-auto max-w-4xl px-4 py-8">
        {view === "search" && (
          <div className="flex flex-col items-center justify-center min-h-[60vh] gap-8">
            <h1 className="text-2xl font-bold text-[var(--color-text-primary)] text-center text-balance">
              오늘은 어떤 발음을 공부해 볼까요~?
            </h1>
            <SearchInput onSubmit={handleSearch} />
          </div>
        )}

        {view === "result" && (
          <div className="space-y-6">
            {/* Back button and input display */}
            <div className="flex items-center gap-4">
              <Button 
                variant="ghost" 
                size="icon" 
                onClick={handleBack}
                className="text-[var(--color-text-secondary)] hover:text-[var(--color-text-primary)]"
              >
                <ArrowLeft className="h-5 w-5" />
              </Button>
              <span className="text-sm text-[var(--color-text-secondary)]">검색 (입력되거나 내 발음 분석 가능)</span>
            </div>

            {/* Original text card */}
            <div className="p-5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)]">
              <p className="text-xl font-medium text-[var(--color-text-primary)]">{searchText}</p>
            </div>

            {/* Two column layout */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
              {/* Left: Standard pronunciation */}
              <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-6">
                <div className="flex items-center justify-between mb-4">
                  <span className="text-sm font-medium text-[var(--color-text-secondary)]">표준 발음 가이드</span>
                  <span className="px-3 py-1 text-xs font-medium rounded-full bg-[var(--color-primary-400)] text-[var(--color-brown-500)]">
                    연음
                  </span>
                </div>
                
                <h2 className="text-2xl font-bold text-[var(--color-text-primary)] mb-6">
                  마신는 바볼 머걷따
                </h2>

                <div className="flex items-center justify-center mb-6">
                  <Mascot mood="neutral" size="lg" />
                </div>

                <div className="flex items-center justify-center gap-4">
                  <Button 
                    variant="outline" 
                    className="gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                  >
                    <SpeakerButton onClick={() => {}} />
                    가이드 듣기
                  </Button>
                </div>
              </div>

              {/* Right: Recording section */}
              <div className="rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6">
                <div className="flex items-center justify-between mb-4">
                  <span className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음을 분석 결과</span>
                </div>

                {!hasRecorded ? (
                  <div className="flex flex-col items-center justify-center py-8 gap-6">
                    <p className="text-[var(--color-text-secondary)]">버튼을 눌러 녹음 시작</p>
                    <RecordButton 
                      state={recordingState} 
                      onClick={handleRecord}
                      size="lg"
                    />
                    <p className="text-sm text-[var(--color-text-secondary)]">
                      {recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 시작하세요"}
                    </p>
                  </div>
                ) : (
                  <div className="space-y-4">
                    <div className="flex items-center justify-between mb-2">
                      <span className="text-sm font-medium text-[var(--color-text-secondary)]">표준 발음 가이드</span>
                      <span className="px-3 py-1 text-xs font-medium rounded-full bg-[var(--color-success)] text-white">
                        분석 완료
                      </span>
                    </div>

                    <Mascot mood="encouraging" size="md" className="mx-auto" />

                    <AnalysisResult
                      title="내 발음"
                      originalText={searchText}
                      highlightedParts={[
                        { text: "마" },
                        { text: "딛", isError: true },
                        { text: "는 바" },
                        { text: "볼", isError: false },
                        { text: " 머걷따" }
                      ]}
                      corrections={[
                        {
                          original: "맛있는역",
                          corrected: "마신는",
                          explanation: "발침은 표준 발음법에 따라 [ㄴ, ㅁ]으로 소리 나는 비음화가 발화됩니다. 마신는으로 연습해 보세요!"
                        }
                      ]}
                    />

                    <Button 
                      className="w-full bg-[var(--color-primary-400)] hover:bg-[var(--color-primary-500)] text-[var(--color-brown-500)]"
                    >
                      <Save className="h-4 w-4 mr-2" />
                      분석 결과 저장하기
                    </Button>
                  </div>
                )}
              </div>
            </div>
          </div>
        )}
      </main>
    </div>
  )
}
