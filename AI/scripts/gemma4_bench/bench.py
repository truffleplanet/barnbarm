"""Speed benchmark for an OpenAI-compatible LLM endpoint (vLLM or similar).

Measures three things on the same target:
  1) Single-user streaming: TTFT (time-to-first-token) and decode tokens/sec.
  2) Concurrent throughput at C in {1, 4, 8, 16}: requests/sec and total tokens/sec.
  3) Long prefill: prefill latency for ~4K input tokens.

Designed to be runtime-agnostic: works against any /v1/chat/completions endpoint.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import time
from dataclasses import dataclass, field

import httpx


SYSTEM_PROMPT = (
    "당신은 한국어 발음을 교정하는 AI 코치입니다. "
    "학습자의 발음 평가 결과를 보고 친절하고 구체적인 피드백을 제공합니다. "
    "L1(모국어) 간섭에 의한 전형적 오류 패턴을 짚어주고, 짧은 연습 문구를 제안합니다."
)

SHORT_USER_PROMPT = (
    "학습자 정보: 모국어=영어, 한국어 학습 6개월\n"
    "발음 평가 문장: '저는 학생입니다.'\n"
    "GOP 점수: 저(0.91) 는(0.88) 학(0.62) 생(0.74) 입(0.85) 니(0.90) 다(0.92)\n"
    "음소 단위 오류: ㅎ→ㅋ 치환 (학), ㅐ→ㅔ 모음 약화 (생)\n"
    "위 결과에 대한 한국어 발음 피드백을 5문장으로 작성해주세요."
)


def make_long_user_prompt(target_tokens: int = 2000) -> str:
    """Build a long input prompt by repeating realistic-looking eval rows.

    Korean text in byte-level BPE is roughly ~3 tokens per Hangul character.
    The base row below is mostly Korean, so we estimate chars ≈ tokens / 2.5
    to stay under the model's context window.
    """
    base_row = (
        "문장: '오늘 날씨가 정말 좋네요.' "
        "GOP: 오(0.92) 늘(0.88) 날(0.81) 씨(0.79) 가(0.85) 정(0.90) 말(0.91) "
        "좋(0.65) 네(0.83) 요(0.94). 오류: ㅈ→ㅊ 무성음화. "
        "L1: English. 학습일수: 124. \n"
    )
    chars_per_token = 0.4  # rough Korean BPE ratio
    target_chars = int(target_tokens * chars_per_token)
    n_rows = max(1, target_chars // len(base_row))
    history = "[지난 학습 이력]\n" + (base_row * n_rows)
    return (
        history
        + "\n위 학습 이력을 바탕으로 학습자에게 맞는 다음 단계 발음 연습 계획을 "
        "5가지 항목으로 제안해주세요. 각 항목은 1문장 이내로 간결하게."
    )


@dataclass
class StreamResult:
    ttft_s: float
    total_s: float
    n_completion_tokens: int
    n_prompt_tokens: int = 0

    @property
    def decode_tps(self) -> float:
        decode_time = max(self.total_s - self.ttft_s, 1e-9)
        # exclude the first token from decode rate (it's measured in TTFT)
        return max(self.n_completion_tokens - 1, 0) / decode_time


@dataclass
class AggResult:
    label: str
    n_requests: int
    wall_time_s: float
    per_request: list[StreamResult] = field(default_factory=list)

    def report(self) -> dict:
        ttfts = [r.ttft_s for r in self.per_request]
        decodes = [r.decode_tps for r in self.per_request]
        completions = sum(r.n_completion_tokens for r in self.per_request)
        prompts = sum(r.n_prompt_tokens for r in self.per_request)
        return {
            "label": self.label,
            "n_requests": self.n_requests,
            "wall_time_s": round(self.wall_time_s, 3),
            "ttft_s": {
                "mean": round(statistics.mean(ttfts), 3),
                "p50": round(statistics.median(ttfts), 3),
                "p95": round(sorted(ttfts)[int(len(ttfts) * 0.95) - 1] if len(ttfts) >= 2 else ttfts[0], 3),
            },
            "decode_tps_per_req": {
                "mean": round(statistics.mean(decodes), 1),
                "p50": round(statistics.median(decodes), 1),
            },
            "agg_completion_tps": round(completions / self.wall_time_s, 1),
            "agg_total_tps": round((completions + prompts) / self.wall_time_s, 1),
            "completion_tokens_total": completions,
            "prompt_tokens_total": prompts,
            "req_per_sec": round(self.n_requests / self.wall_time_s, 2),
        }


async def stream_one(
    client: httpx.AsyncClient,
    url: str,
    model: str,
    user_prompt: str,
    max_tokens: int,
    temperature: float = 0.7,
) -> StreamResult:
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {"role": "user", "content": user_prompt},
        ],
        "stream": True,
        "stream_options": {"include_usage": True},
        "max_tokens": max_tokens,
        "temperature": temperature,
    }
    t0 = time.perf_counter()
    ttft: float | None = None
    n_completion = 0
    n_prompt = 0
    async with client.stream("POST", url, json=payload, timeout=300.0) as resp:
        resp.raise_for_status()
        async for line in resp.aiter_lines():
            if not line or not line.startswith("data:"):
                continue
            data = line.removeprefix("data:").strip()
            if data == "[DONE]":
                break
            chunk = json.loads(data)
            choices = chunk.get("choices") or []
            if choices:
                delta = choices[0].get("delta", {})
                if delta.get("content"):
                    if ttft is None:
                        ttft = time.perf_counter() - t0
                    n_completion += 1  # rough: 1 chunk ~ 1 token (server-dependent)
            usage = chunk.get("usage")
            if usage:
                # vLLM emits final usage frame with exact token counts
                n_completion = usage.get("completion_tokens", n_completion)
                n_prompt = usage.get("prompt_tokens", n_prompt)
    total = time.perf_counter() - t0
    return StreamResult(ttft_s=ttft or total, total_s=total, n_completion_tokens=n_completion, n_prompt_tokens=n_prompt)


async def run_concurrency(
    base_url: str, model: str, concurrency: int, n_requests: int, user_prompt: str, max_tokens: int
) -> AggResult:
    url = f"{base_url}/v1/chat/completions"
    sem = asyncio.Semaphore(concurrency)

    async with httpx.AsyncClient(http2=False) as client:
        async def task(_i: int) -> StreamResult:
            async with sem:
                return await stream_one(client, url, model, user_prompt, max_tokens)

        t0 = time.perf_counter()
        results = await asyncio.gather(*(task(i) for i in range(n_requests)))
        wall = time.perf_counter() - t0

    return AggResult(
        label=f"concurrency={concurrency}, n={n_requests}",
        n_requests=n_requests,
        wall_time_s=wall,
        per_request=results,
    )


async def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--base-url", default="http://127.0.0.1:8000")
    p.add_argument("--model", required=True)
    p.add_argument("--max-tokens", type=int, default=256)
    p.add_argument("--warmup", type=int, default=2)
    p.add_argument("--single-runs", type=int, default=5)
    p.add_argument("--concurrency", type=int, nargs="+", default=[1, 4, 8, 16])
    p.add_argument("--per-conc-n", type=int, default=16, help="requests per concurrency level")
    p.add_argument("--long-prefill-tokens", type=int, default=4000)
    p.add_argument("--out", default="results.json")
    args = p.parse_args()

    url = f"{args.base_url}/v1/chat/completions"
    print(f"[bench] target: {url}, model: {args.model}")

    async with httpx.AsyncClient() as client:
        print(f"[bench] warmup x{args.warmup} ...")
        for _ in range(args.warmup):
            await stream_one(client, url, args.model, SHORT_USER_PROMPT, max_tokens=64)

        print(f"[bench] single-user x{args.single_runs} (short prompt) ...")
        single = []
        for _ in range(args.single_runs):
            r = await stream_one(client, url, args.model, SHORT_USER_PROMPT, max_tokens=args.max_tokens)
            single.append(r)
            print(f"  ttft={r.ttft_s*1000:.0f}ms decode={r.decode_tps:.1f}tok/s "
                  f"completion={r.n_completion_tokens} prompt={r.n_prompt_tokens}")

        single_agg = AggResult(
            label="single_user_short",
            n_requests=len(single),
            wall_time_s=sum(r.total_s for r in single),
            per_request=single,
        )

        print(f"[bench] long prefill (~{args.long_prefill_tokens} input tokens) ...")
        long_prompt = make_long_user_prompt(args.long_prefill_tokens)
        long_runs = []
        for _ in range(3):
            r = await stream_one(client, url, args.model, long_prompt, max_tokens=128)
            long_runs.append(r)
            print(f"  prompt_tokens={r.n_prompt_tokens} ttft={r.ttft_s*1000:.0f}ms "
                  f"decode={r.decode_tps:.1f}tok/s")
        long_agg = AggResult(
            label=f"long_prefill_{args.long_prefill_tokens}",
            n_requests=len(long_runs),
            wall_time_s=sum(r.total_s for r in long_runs),
            per_request=long_runs,
        )

    conc_results: list[AggResult] = []
    for c in args.concurrency:
        print(f"[bench] concurrency={c}, n={args.per_conc_n} ...")
        agg = await run_concurrency(args.base_url, args.model, c, args.per_conc_n, SHORT_USER_PROMPT, args.max_tokens)
        rep = agg.report()
        print(f"  wall={rep['wall_time_s']}s req/s={rep['req_per_sec']} "
              f"agg_completion_tps={rep['agg_completion_tps']} "
              f"ttft_p50={rep['ttft_s']['p50']*1000:.0f}ms ttft_p95={rep['ttft_s']['p95']*1000:.0f}ms")
        conc_results.append(agg)

    out = {
        "target": args.base_url,
        "model": args.model,
        "single_user_short": single_agg.report(),
        "long_prefill": long_agg.report(),
        "concurrency_sweep": [a.report() for a in conc_results],
    }
    with open(args.out, "w", encoding="utf-8") as f:
        json.dump(out, f, ensure_ascii=False, indent=2)
    print(f"[bench] wrote {args.out}")


if __name__ == "__main__":
    asyncio.run(main())
