"use client"

import { useMemo, useState } from "react"
import { Lightbulb } from "lucide-react"

import { Header } from "@/components/shared/header"
import { Mascot } from "@/components/shared/mascot"
import { Button } from "@/components/ui/button"
import { AudioVisualizer } from "@/features/pronunciation/components/audio-visualizer"
import { ProgressBar } from "@/features/pronunciation/components/progress-bar"
import { RecordButton } from "@/features/pronunciation/components/record-button"

type FeedbackLevel = "좋음" | "중간" | "보완 필요"
type GroupId = "greeting" | "restaurant" | "smalltalk"
type ViewState = "group" | "practice" | "result"

type PracticeFeedback = {
  userAnswer: string
  context: FeedbackLevel
  pronunciation: FeedbackLevel
  summary: string
  tip?: string
}

type PracticeStep = {
  sentence: string
  phonetic: string
}

type ScenarioItem = {
  id: string
  groupId: GroupId
  groupLabel: string
  title: string
  prompt: string
  exampleAnswer: string
  phonetic: string
  feedback: PracticeFeedback
  steps?: PracticeStep[]
}

const groups: { id: GroupId; label: string; description: string }[] = [
  { id: "greeting", label: "인사하기", description: "처음 만남, 오랜만의 재회처럼 인사 표현을 연습해요." },
  { id: "restaurant", label: "식당 가기", description: "주문하기, 계산하기처럼 식당에서 자주 쓰는 표현을 익혀요." },
  { id: "smalltalk", label: "가벼운 대화", description: "날씨, 주말 이야기처럼 자연스러운 대화 시작을 연습해요." },
]

const scenarioItems: ScenarioItem[] = [
  {
    id: "greeting-friend-1",
    groupId: "greeting",
    groupLabel: "인사하기",
    title: "인사 - 친구 만나기",
    prompt: "오랜만에 만난 친구를 반갑게 만나는 상황입니다. 어떻게 말하면 좋을까요?",
    exampleAnswer: "정말 오랜만이다! 잘 지냈어?",
    phonetic: "[정말 오랜마니다! 잘 지내써?]",
    feedback: {
      userAnswer: "안녕하세요.",
      context: "중간",
      pronunciation: "좋음",
      summary: "친구를 만났을 때 예의 있는 표현이지만, 오랜만에 만난 친구에게는 조금 딱딱하게 들릴 수 있습니다.",
      tip: "친한 친구를 만났을 때는 반가움을 먼저 드러내는 표현이 자연스럽습니다.",
    },
  },
  {
    id: "greeting-formal-1",
    groupId: "greeting",
    groupLabel: "인사하기",
    title: "인사 - 공손한 인사",
    prompt: "처음 만나는 선생님께 공손하게 인사하는 상황입니다. 어떻게 말하면 좋을까요?",
    exampleAnswer: "안녕하세요. 잘 부탁드립니다.",
    phonetic: "[안녕하세요. 잘 부탁뜨림니다.]",
    feedback: {
      userAnswer: "만나서 반가워요.",
      context: "중간",
      pronunciation: "좋음",
      summary: "의미는 전달되지만 처음 만나는 선생님께는 더 공손한 표현이 적절합니다.",
      tip: "처음 만나는 어른에게는 '안녕하세요'와 '잘 부탁드립니다'를 함께 쓰면 좋습니다.",
    },
  },
  {
    id: "restaurant-order-1",
    groupId: "restaurant",
    groupLabel: "식당 가기",
    title: "식당 - 주문",
    prompt: "식당에서 김밥을 주문하는 상황입니다. 어떻게 말해야 할까요?",
    exampleAnswer: "김밥 한 줄 주세요.",
    phonetic: "[김빱 한 줄 주세요]",
    feedback: {
      userAnswer: "김밥을 먹고싶어요.",
      context: "중간",
      pronunciation: "좋음",
      summary: "김밥을 주문하는 상황에선 “김밥 한 줄 주세요”라는 표현이 적합합니다. 김밥을 먹고싶다는 표현은 다소 부족합니다. 발음은 완벽해요!",
      tip: "주문 상황에서는 '먹고 싶어요'보다 '주세요'를 쓰면 더 자연스럽습니다.",
    },
  },
  {
    id: "restaurant-order-2",
    groupId: "restaurant",
    groupLabel: "식당 가기",
    title: "식당 - 주문",
    prompt: "먹고 갈지 포장할지 알려줘야 하는 상황입니다. 어떻게 말해야 할까요?",
    exampleAnswer: "먹고 갈게요.",
    phonetic: "[먹꼬 갈게요]",
    feedback: {
      userAnswer: "여기서 먹을게요.",
      context: "좋음",
      pronunciation: "좋음",
      summary: "상황에 잘 맞는 표현입니다. 의도가 분명하게 전달되고 발음도 자연스럽습니다.",
    },
    steps: [
      { sentence: "먹고", phonetic: "[먹꼬]" },
      { sentence: "갈게요", phonetic: "[갈게요]" },
      { sentence: "먹고 갈게요.", phonetic: "[먹꼬 갈게요]" },
    ],
  },
  {
    id: "restaurant-pay-1",
    groupId: "restaurant",
    groupLabel: "식당 가기",
    title: "식당 - 계산",
    prompt: "주문한 김밥을 계산해야 합니다. 어떻게 말해야 할까요?",
    exampleAnswer: "계산할게요.",
    phonetic: "[계사날게요]",
    feedback: {
      userAnswer: "얼마예요?",
      context: "중간",
      pronunciation: "좋음",
      summary: "가격을 묻는 표현으로 의미는 통하지만, 계산을 먼저 요청하는 상황이라면 “계산할게요”가 더 자연스럽습니다.",
      tip: "계산 상황에서는 먼저 계산 의사를 밝히고 필요하면 가격을 물어보세요.",
    },
  },
  {
    id: "smalltalk-weather-1",
    groupId: "smalltalk",
    groupLabel: "가벼운 대화",
    title: "대화 - 날씨",
    prompt: "처음 대화를 시작하면서 오늘 날씨 이야기를 꺼내는 상황입니다. 어떻게 말하면 좋을까요?",
    exampleAnswer: "오늘 날씨가 정말 좋네요.",
    phonetic: "[오늘 날씨가 정말 존네요]",
    feedback: {
      userAnswer: "오늘 날씨가 좋아요.",
      context: "좋음",
      pronunciation: "좋음",
      summary: "가볍게 대화를 시작하기에 자연스러운 표현입니다.",
    },
  },
  {
    id: "smalltalk-weekend-1",
    groupId: "smalltalk",
    groupLabel: "가벼운 대화",
    title: "대화 - 주말",
    prompt: "상대방에게 지난 주말에 무엇을 했는지 묻는 상황입니다. 어떻게 말하면 좋을까요?",
    exampleAnswer: "주말에 뭐 하셨어요?",
    phonetic: "[주말레 뭐 하셔써요]",
    feedback: {
      userAnswer: "주말에 뭐 했어요?",
      context: "좋음",
      pronunciation: "중간",
      summary: "의미 전달은 자연스럽고 상황에도 잘 맞습니다. 조금 더 공손하게 말하면 더 좋습니다.",
      tip: "'하셨어요'를 한 번에 부드럽게 연결해 보세요.",
    },
  },
]

const levelTone: Record<FeedbackLevel, string> = {
  좋음: "bg-[#e8f6ec] text-[#2f8f4e]",
  중간: "bg-[#fff3df] text-[#c07b1f]",
  "보완 필요": "bg-[#fdeaea] text-[#d45c5c]",
}

function getRandomScenarioByGroup(groupId: GroupId, excludeId?: string) {
  const items = scenarioItems.filter((item) => item.groupId === groupId)
  if (items.length === 1) return items[0]
  const candidates = excludeId ? items.filter((item) => item.id !== excludeId) : items
  return candidates[Math.floor(Math.random() * candidates.length)]
}

export default function ConversationPage() {
  const [view, setView] = useState<ViewState>("group")
  const [selectedGroup, setSelectedGroup] = useState<GroupId | null>(null)
  const [selectedScenario, setSelectedScenario] = useState<ScenarioItem | null>(null)
  const [currentPracticeIndex, setCurrentPracticeIndex] = useState(0)
  const [recordingState, setRecordingState] = useState<"idle" | "recording" | "complete">("idle")
  const [showHint, setShowHint] = useState(false)

  const practiceItems = useMemo(() => {
    if (!selectedScenario) return []
    return selectedScenario.steps ?? [{ sentence: selectedScenario.exampleAnswer, phonetic: selectedScenario.phonetic }]
  }, [selectedScenario])

  const currentPracticeItem = practiceItems[currentPracticeIndex] ?? null

  const resetPracticeUi = () => {
    setCurrentPracticeIndex(0)
    setRecordingState("idle")
    setShowHint(false)
  }

  const handleSelectGroup = (groupId: GroupId) => {
    setSelectedGroup(groupId)
    setSelectedScenario(getRandomScenarioByGroup(groupId))
    resetPracticeUi()
    setView("practice")
  }

  const handleRecord = () => {
    if (recordingState === "idle") {
      setRecordingState("recording")
      return
    }

    if (recordingState === "recording") {
      setRecordingState("complete")
      setView("result")
    }
  }

  const handleRetry = () => {
    setRecordingState("idle")
    setShowHint(false)
    setView("practice")
  }

  const handleNextStep = () => {
    if (currentPracticeIndex < practiceItems.length - 1) {
      setCurrentPracticeIndex((prev) => prev + 1)
      setRecordingState("idle")
      setShowHint(false)
      setView("practice")
      return
    }

    setView("group")
    setSelectedScenario(null)
    resetPracticeUi()
  }

  const handleAnotherScenario = () => {
    if (!selectedGroup) {
      setView("group")
      return
    }

    setSelectedScenario((prev) => getRandomScenarioByGroup(selectedGroup, prev?.id))
    resetPracticeUi()
    setView("practice")
  }

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="mx-auto max-w-5xl px-4 py-8">
        {view === "group" && (
          <section className="space-y-8 py-8">
            <div className="space-y-3 text-center">
              <p className="text-sm font-medium text-[var(--color-brown-300)]">실전 회화</p>
              <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">어떤 상황부터 말해 볼까요?</h1>
              <p className="mx-auto max-w-2xl text-sm leading-7 text-[var(--color-text-secondary)]">
                인사하기, 식당 가기, 가벼운 대화처럼 자주 마주치는 장면을 고르고 자연스럽게 말하는 연습을 해 보세요.
              </p>
            </div>

            <div className="grid gap-4 md:grid-cols-3">
              {groups.map((group) => (
                <button
                  key={group.id}
                  type="button"
                  onClick={() => handleSelectGroup(group.id)}
                  className="group rounded-2xl border border-[var(--color-border)] bg-[var(--color-surface)] p-6 text-left shadow-[0_10px_24px_rgba(91,58,41,0.04)] transition-all hover:-translate-y-1 hover:border-[var(--color-primary-400)] hover:bg-[var(--color-primary-100)]"
                >
                  <div className="mb-4 inline-flex rounded-full bg-[var(--color-brown-100)] px-3 py-1 text-sm font-bold text-[var(--color-brown-400)]">
                    {group.label}
                  </div>
                  <p className="text-sm leading-7 text-[var(--color-text-secondary)]">{group.description}</p>
                </button>
              ))}
            </div>
          </section>
        )}

        {view === "practice" && selectedScenario && currentPracticeItem && (
          <section className="space-y-6 py-8">
            <div className="space-y-3 text-center">
              <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
              <div className="flex flex-wrap items-center justify-center gap-3">
                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                <Button
                  variant="outline"
                  onClick={handleAnotherScenario}
                  className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                >
                  다른 상황 보기
                </Button>
              </div>
            </div>

            {practiceItems.length > 1 ? <ProgressBar current={currentPracticeIndex + 1} total={practiceItems.length} /> : null}

            <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
              <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
              <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
            </div>

            <div className="grid min-h-[360px] gap-6 md:grid-cols-[0.9fr_1.1fr]">
              <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10">
                <div className="rounded-[24px] bg-transparent px-4 py-2">
                  <Mascot mood="encouraging" size="lg" className="scale-[1.2]" />
                </div>
              </div>

              <div className="flex flex-col rounded-[28px] border border-[var(--color-border)] bg-white px-8 py-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                <p className="text-sm font-medium text-[var(--color-text-secondary)]">내 발음 분석 결과</p>

                <div className="flex flex-1 flex-col items-center justify-center rounded-[24px] px-6 py-4 text-center">
                  <p className="mb-8 text-2xl font-bold text-[var(--color-brown-400)]">녹음 버튼을 눌러 답변해 보세요</p>
                  <AudioVisualizer active={recordingState === "recording"} className="mb-6 max-w-md" />
                  <RecordButton
                    state={recordingState}
                    onClick={handleRecord}
                    size="lg"
                    className="h-24 w-24 rounded-full bg-[var(--color-brown-200)] text-[var(--color-brown-500)] hover:bg-[var(--color-brown-300)]"
                  />
                  <p className="mt-8 text-lg font-bold text-[var(--color-brown-400)]">
                    {recordingState === "recording" ? "녹음 중..." : "마이크를 눌러 녹음을 시작하세요"}
                  </p>
                </div>
              </div>
            </div>
          </section>
        )}

        {view === "result" && selectedScenario && (
          <section className="space-y-6 py-8">
            <div className="space-y-3 text-center">
              <p className="text-sm font-medium text-[var(--color-brown-300)]">{selectedScenario.groupLabel}</p>
              <div className="flex flex-wrap items-center justify-center gap-3">
                <h1 className="text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.title}</h1>
                <Button
                  variant="outline"
                  onClick={handleAnotherScenario}
                  className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                >
                  다른 상황 보기
                </Button>
              </div>
            </div>

            <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-8 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
              <p className="text-sm font-medium text-[var(--color-text-secondary)]">주어진 상황</p>
              <p className="mt-4 text-2xl font-bold leading-10 text-[var(--color-text-primary)]">{selectedScenario.prompt}</p>
            </div>

            <div className="grid gap-6 md:grid-cols-[0.9fr_1.1fr]">
              <div className="flex flex-col items-center justify-end rounded-[28px] bg-[var(--color-primary-100)] px-8 py-10 text-center">
                <Mascot mood="happy" size="lg" className="scale-[1.2]" />
                <div className="mt-8 flex flex-wrap justify-center gap-3">
                  <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[selectedScenario.feedback.context]}`}>
                    맥락 {selectedScenario.feedback.context}
                  </span>
                  <span className={`inline-flex rounded-full px-3 py-1 text-sm font-bold ${levelTone[selectedScenario.feedback.pronunciation]}`}>
                    발음 {selectedScenario.feedback.pronunciation}
                  </span>
                </div>
              </div>

              <div className="rounded-[28px] border border-[var(--color-border)] bg-white p-6 shadow-[0_10px_24px_rgba(91,58,41,0.06)]">
                <div className="rounded-[24px] bg-[var(--color-primary-100)] px-6 py-6">
                  <p className="text-sm font-medium text-[var(--color-text-secondary)]">당신의 답변</p>
                  <p className="mt-3 text-3xl font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.userAnswer}</p>
                </div>

                <div className="mt-5 grid gap-3 sm:grid-cols-2">
                  <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">맥락</p>
                    <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.context}</p>
                  </div>
                  <div className="rounded-[20px] border border-[var(--color-border)] bg-[var(--color-surface)] px-5 py-4">
                    <p className="text-sm font-medium text-[var(--color-text-secondary)]">발음</p>
                    <p className="mt-2 text-lg font-bold text-[var(--color-text-primary)]">{selectedScenario.feedback.pronunciation}</p>
                  </div>
                </div>

                <div className="mt-5 rounded-[24px] border-l-4 border-[var(--color-warning)] bg-[var(--color-warning)]/10 px-6 py-6">
                  <p className="text-sm font-medium text-[var(--color-text-secondary)]">총평</p>
                  <p className="mt-3 text-sm leading-7 text-[var(--color-text-primary)]">{selectedScenario.feedback.summary}</p>

                  {selectedScenario.feedback.tip ? (
                    <div className="mt-5">
                      <Button
                        variant="outline"
                        onClick={() => setShowHint((prev) => !prev)}
                        className="gap-2 border-[var(--color-brown-200)] text-[var(--color-brown-400)]"
                      >
                        <Lightbulb className="h-4 w-4" />
                        표현 팁 보기
                      </Button>
                      {showHint ? <p className="mt-4 text-sm leading-7 text-[var(--color-text-secondary)]">{selectedScenario.feedback.tip}</p> : null}
                    </div>
                  ) : null}
                </div>

                <div className="mt-6 flex flex-wrap gap-3">
                  <Button onClick={handleRetry} className="bg-[var(--color-primary-400)] text-[var(--color-brown-500)] hover:bg-[var(--color-primary-500)]">
                    다시 답변하기
                  </Button>
                  <Button
                    variant="outline"
                    onClick={handleNextStep}
                    className="border-[var(--color-brown-200)] text-[var(--color-brown-400)] hover:bg-[var(--color-brown-100)]"
                  >
                    처음으로
                  </Button>
                </div>
              </div>
            </div>
          </section>
        )}
      </main>
    </div>
  )
}
