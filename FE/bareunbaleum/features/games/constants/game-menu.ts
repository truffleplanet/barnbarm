import { Clock3, Mic2 } from "lucide-react";
import type { LucideIcon } from "lucide-react";

export const GAME_ROUTES = {
  hub: "/games",
  speedChallenge: "/games/speed-challenge",
  soloPass: "/games/solo-pass",
  ranking: "/games/ranking",
} as const;

export const GAME_HUB_COPY = {
  title: "게임 목록",
  titleSuffix: "^^",
  description: "원하는 방식의 발음 게임을 선택하고, 학습 랭킹도 바로 확인해 보세요.",
} as const;

export type GameMenuItem = {
  id: string;
  title: string;
  description: string;
  href: string;
  badge: string;
  icon: LucideIcon;
};

export const GAME_MENU_ITEMS: ReadonlyArray<GameMenuItem> = [
  {
    id: "speed-challenge",
    title: "제한 시간 내에 빨리 말하기 게임!",
    description: "짧은 시간 안에 문장을 빠르게 말하며 발음 집중력을 높여요.",
    href: GAME_ROUTES.speedChallenge,
    badge: "스피드 모드",
    icon: Clock3,
  },
  {
    id: "solo-pass",
    title: "혼자 발음 통과 게임!",
    description: "단어와 문장을 차근차근 통과하며 혼자서 발음 정확도를 쌓아요.",
    href: GAME_ROUTES.soloPass,
    badge: "개인 연습 모드",
    icon: Mic2,
  },
];
