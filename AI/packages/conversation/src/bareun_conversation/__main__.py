"""Interactive CLI demo for the Korean conversation tutor.

Run:

    python -m bareun_conversation --scenario restaurant
"""

from __future__ import annotations

import argparse
import sys

from .client import GemmaTutorClient, TutorParseError
from .scenarios import SCENARIOS
from .session import TutorSession

_DIM = "\033[2m"
_RESET = "\033[0m"
_BOLD = "\033[1m"


def _print_tutor(text: str) -> None:
    print(f"{_BOLD}[Tutor]{_RESET} {text}")


def _print_eval(score: int, description: str) -> None:
    print(f"{_DIM}[Score {score}/100] {description}{_RESET}")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="bareun_conversation")
    p.add_argument("--scenario", default="restaurant", choices=sorted(SCENARIOS.keys()))
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--model", default="gemma-4-e4b-gguf")
    p.add_argument("--temperature", type=float, default=0.7)
    p.add_argument("--max-tokens", type=int, default=512)
    args = p.parse_args(argv)

    scenario = SCENARIOS[args.scenario]
    client = GemmaTutorClient(
        base_url=args.base_url,
        model=args.model,
        temperature=args.temperature,
        max_tokens=args.max_tokens,
    )
    session = TutorSession(scenario, client)

    print(f"{_BOLD}[Topic]{_RESET} {scenario.topic}")
    print(f"{_DIM}{scenario.situation}{_RESET}")
    _print_tutor(session.opening())
    print(f"{_DIM}(:q to quit){_RESET}")

    while True:
        try:
            user = input("You> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not user:
            continue
        if user in {":q", ":quit", "exit", "quit"}:
            return 0
        try:
            result = session.user_turn(user)
        except TutorParseError as e:
            print(f"{_DIM}[error] {e}{_RESET}")
            continue
        _print_eval(result.score, result.description)
        _print_tutor(result.next_question)


if __name__ == "__main__":
    sys.exit(main())
