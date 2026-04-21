"use client";

import { useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { ChevronRight } from "lucide-react";

import { Header } from "@/components/shared/header";
import { Button } from "@/components/ui/button";

import { GAME_ROUTES } from "@/features/games/constants/game-menu";
import { GamePlayBoard } from "@/features/games/speed-challenge/components/game-play-board";
import { GameTopStatusBar } from "@/features/games/speed-challenge/components/game-top-status-bar";
import { ParticipantResultList } from "@/features/games/speed-challenge/components/participant-result-list";
import { ResultCard } from "@/features/games/speed-challenge/components/result-card";
import { SpeechActionButton } from "@/features/games/speed-challenge/components/speech-action-button";
import {
  GAME_STATUS_LABELS,
  SPEED_GAME_CONFIG,
  SPEED_GAME_PARTICIPANTS,
  SPEED_GAME_ROUNDS,
  SPEED_ROUND_SCORE_UPDATES,
  type GameParticipant,
  type RankedParticipant,
  type SpeedChallengeView,
  type SpeechGameStatus,
} from "@/features/games/speed-challenge/constants/speed-challenge-data";

function assignRanks(participants: ReadonlyArray<GameParticipant>): RankedParticipant[] {
  const sortedByScore = [...participants].sort((a, b) => b.score - a.score);
  const rankById = new Map(sortedByScore.map((participant, index) => [participant.id, index + 1]));

  return participants.map((participant) => ({
    ...participant,
    rank: rankById.get(participant.id) ?? participants.length,
  }));
}

function getInitialParticipants() {
  return assignRanks(SPEED_GAME_PARTICIPANTS.map((participant) => ({ ...participant })));
}

export default function SpeedChallengePage() {
  const router = useRouter();

  const [view, setView] = useState<SpeedChallengeView>("play");
  const [gameStatus, setGameStatus] = useState<SpeechGameStatus>("idle");
  const [participants, setParticipants] = useState<RankedParticipant[]>(getInitialParticipants);
  const [roundIndex, setRoundIndex] = useState(0);
  const [remainingTime, setRemainingTime] = useState<number>(
    SPEED_GAME_CONFIG.roundTimeLimit,
  );

  const totalRounds = SPEED_GAME_ROUNDS.length;
  const currentRound = SPEED_GAME_ROUNDS[roundIndex];

  const topParticipants = useMemo(
    () => [...participants].sort((a, b) => a.rank - b.rank).slice(0, 3),
    [participants],
  );

  const myResult = useMemo(
    () => participants.find((participant) => participant.isMe) ?? participants[0],
    [participants],
  );

  const timeProgress = (remainingTime / SPEED_GAME_CONFIG.roundTimeLimit) * 100;

  const finishRound = useCallback(() => {
    const roundScoreUpdate = SPEED_ROUND_SCORE_UPDATES[roundIndex];

    setParticipants((currentParticipants) =>
      assignRanks(
        currentParticipants.map((participant) => ({
          ...participant,
          score: participant.score + roundScoreUpdate[participant.id],
        })),
      ),
    );

    const isLastRound = roundIndex >= totalRounds - 1;

    if (isLastRound) {
      setGameStatus("completed");
      setView("single-result");
      return;
    }

    setRoundIndex((currentValue) => currentValue + 1);
    setRemainingTime(SPEED_GAME_CONFIG.roundTimeLimit);
    setGameStatus("idle");
  }, [roundIndex, totalRounds]);

  useEffect(() => {
    if (gameStatus !== "listening") {
      return;
    }

    const timer = window.setInterval(() => {
      setRemainingTime((currentValue) => {
        if (currentValue <= 1) {
          window.clearInterval(timer);
          setGameStatus("processing");
          return 0;
        }

        return currentValue - 1;
      });
    }, 1000);

    return () => window.clearInterval(timer);
  }, [gameStatus]);

  useEffect(() => {
    if (gameStatus !== "processing") {
      return;
    }

    const processingTimer = window.setTimeout(
      () => finishRound(),
      SPEED_GAME_CONFIG.processingDelayMs,
    );

    return () => window.clearTimeout(processingTimer);
  }, [finishRound, gameStatus]);

  const handleSpeechAction = () => {
    if (gameStatus === "idle") {
      setGameStatus("listening");
      return;
    }

    if (gameStatus === "listening") {
      setGameStatus("processing");
    }
  };

  const handleExitGame = () => {
    if (window.confirm("게임을 나가시겠습니까?")) {
      router.push(GAME_ROUTES.hub);
    }
  };

  return (
    <div className="min-h-screen bg-[var(--color-bg)]">
      <Header />

      <main className="relative isolate overflow-hidden">
        <div
          aria-hidden
          className="pointer-events-none absolute inset-x-0 top-0 h-72 bg-[radial-gradient(ellipse_at_top,_var(--color-primary-200)_0%,_transparent_72%)]"
        />

        <div className="relative mx-auto w-full max-w-6xl px-4 pb-16 pt-8 sm:px-6 lg:px-8">
          {view === "play" && (
            <>
              <GameTopStatusBar
                round={roundIndex + 1}
                totalRounds={totalRounds}
                currentRound={currentRound}
                remainingTime={remainingTime}
                timeProgress={timeProgress}
                topParticipants={topParticipants}
              />

              <div className="mt-5">
                <GamePlayBoard participants={participants} status={gameStatus} />
              </div>

              <section
                aria-label="음성 입력 액션"
                className="mt-5 rounded-2xl border border-[var(--color-border)] bg-[var(--color-primary-100)] p-4 shadow-sm sm:p-6"
              >
                <div className="flex justify-center">
                  <SpeechActionButton status={gameStatus} onAction={handleSpeechAction} />
                </div>
                <p className="mt-4 text-center text-sm text-[var(--color-text-secondary)]">
                  {GAME_STATUS_LABELS[gameStatus]}
                </p>
              </section>

              <div className="mt-4 flex justify-start">
                <Button
                  type="button"
                  variant="secondary"
                  className="border border-[var(--color-border)] text-[var(--color-brown-500)]"
                  onClick={handleExitGame}
                >
                  나가기
                </Button>
              </div>
            </>
          )}

          {view === "single-result" && (
            <section className="mx-auto max-w-3xl pt-10 text-center sm:pt-16">
              <h1 className="text-4xl font-bold tracking-tight text-[var(--color-text-primary)] sm:text-5xl">
                게임이 종료되었습니다
              </h1>

              <div className="mt-10 flex justify-center">
                <ResultCard participant={myResult} large highlight />
              </div>

              <div className="mt-10 flex justify-center">
                <Button
                  type="button"
                  variant="secondary"
                  size="lg"
                  className="rounded-xl border border-[var(--color-border)] px-6 text-base font-semibold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-200)]"
                  onClick={() => setView("full-result")}
                >
                  전체 결과
                  <ChevronRight className="h-4 w-4" aria-hidden />
                </Button>
              </div>
            </section>
          )}

          {view === "full-result" && (
            <section className="pt-8 text-center sm:pt-12">
              <h1 className="text-4xl font-bold tracking-tight text-[var(--color-text-primary)] sm:text-5xl">
                전체 결과
              </h1>
              <p className="mt-5 text-3xl font-bold text-[var(--color-text-primary)] sm:text-4xl">
                {myResult.name}님 {myResult.rank}등 하셨습니다~!
              </p>

              <ParticipantResultList participants={participants} />

              <div className="mt-10 flex justify-center">
                <Button
                  asChild
                  variant="secondary"
                  size="lg"
                  className="rounded-xl border border-[var(--color-border)] px-6 text-base font-semibold text-[var(--color-brown-500)] hover:bg-[var(--color-primary-200)]"
                >
                  <Link href={GAME_ROUTES.hub}>
                    처음으로
                    <ChevronRight className="h-4 w-4" aria-hidden />
                  </Link>
                </Button>
              </div>
            </section>
          )}
        </div>
      </main>
    </div>
  );
}
