export type ParticipantId = "me" | "duri" | "hana" | "minho";

export type SpeechGameStatus = "idle" | "listening" | "processing" | "completed";
export type SpeedChallengeView = "play" | "single-result" | "full-result";

export type SpeedRound = {
  id: number;
  prompt: string;
  hint: string;
};

export type GameParticipant = {
  id: ParticipantId;
  name: string;
  avatarLabel: string;
  score: number;
  isMe?: boolean;
};

export type RankedParticipant = GameParticipant & {
  rank: number;
};

export const SPEED_GAME_CONFIG = {
  title: "제한 시간 내에 빨리 말하기 게임",
  roundTimeLimit: 20,
  processingDelayMs: 1200,
} as const;

export const SPEED_GAME_ROUNDS: ReadonlyArray<SpeedRound> = [
  {
    id: 1,
    prompt: "말",
    hint: "짧고 또렷하게 한 번에 말해 보세요.",
  },
  {
    id: 2,
    prompt: "발음은 꾸준함이 만든다",
    hint: "문장 전체를 끊기지 않게 빠르게 말해 보세요.",
  },
  {
    id: 3,
    prompt: "오늘도 정확한 소리로 연습 완료",
    hint: "속도와 정확도를 함께 유지해 보세요.",
  },
];

export const SPEED_GAME_PARTICIPANTS: ReadonlyArray<GameParticipant> = [
  { id: "me", name: "나", avatarLabel: "나", score: 0, isMe: true },
  { id: "duri", name: "두리", avatarLabel: "두", score: 0 },
  { id: "hana", name: "하나", avatarLabel: "하", score: 0 },
  { id: "minho", name: "민호", avatarLabel: "민", score: 0 },
];

export const SPEED_ROUND_SCORE_UPDATES: ReadonlyArray<Record<ParticipantId, number>> = [
  { me: 30, duri: 34, hana: 28, minho: 24 },
  { me: 33, duri: 32, hana: 30, minho: 25 },
  { me: 32, duri: 36, hana: 30, minho: 24 },
];

export const GAME_STATUS_LABELS: Record<SpeechGameStatus, string> = {
  idle: "마이크 버튼을 눌러 발화를 시작하세요.",
  listening: "녹음 중입니다. 다시 누르면 발화를 종료합니다.",
  processing: "발음을 분석하는 중입니다.",
  completed: "모든 라운드가 끝났습니다.",
};
