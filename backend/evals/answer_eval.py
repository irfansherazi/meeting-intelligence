"""End-to-end answer quality: ask each golden question through /api/chat and grade the answer.

    OPENAI_API_KEY=... uv run python -m evals.answer_eval --api http://localhost:8000

The judge uses ANTHROPIC_API_KEY if set, otherwise OPENAI_API_KEY. Each run makes roughly
60 model calls (answers plus judging), so mind the cost; --limit N runs the first N questions.

Two checks per question:
  1. Deterministic: the answer cites a passage that covers the expected moment
     (or, for unanswerable questions, cites nothing).
  2. Model-graded: a judge compares the answer with the expected answer.
The judge sees the expected answer, so it grades agreement, not plausibility.
"""

import argparse
import json
import os

import httpx
from pydantic import BaseModel, Field

from evals.common import RESULTS, covers, load_golden, meeting_ids

JUDGE_PROMPT = """\
You are grading an assistant that answers questions about meeting transcripts. Compare the \
assistant's answer with the expected answer written by someone who read the transcripts.

- correct: the answer states the key facts of the expected answer and contradicts none of them.
- partial: some key facts are present, others are missing; nothing is contradicted.
- incorrect: a key fact is wrong, or the answer invents content.

When the expected answer says the transcripts do not cover the question, an answer that says it \
could not find the information is correct, and any confident answer is incorrect. Extra detail \
that does not contradict the expected answer is fine. Ignore citation markers like [c12]."""


class Verdict(BaseModel):
    reasoning: str = Field(description="One or two sentences comparing the answers.")
    verdict: str = Field(description="One of: correct, partial, incorrect.")


def ask(client: httpx.Client, question: str) -> dict:
    answer, citations, done, error = "", [], {}, None
    with client.stream("POST", "/api/chat", json={"question": question}) as response:
        response.raise_for_status()
        for line in response.iter_lines():
            if not line.startswith("data: "):
                continue
            event = json.loads(line[6:])
            if event["type"] == "token":
                answer += event["text"]
            elif event["type"] == "reset":
                answer = ""
            elif event["type"] == "citations":
                citations = event["citations"]
            elif event["type"] == "done":
                done = event
            elif event["type"] == "error":
                error = event["message"]
    return {"answer": answer.strip(), "citations": citations, "done": done, "error": error}


JUDGE_DEFAULTS = {"anthropic": "claude-opus-5-5", "openai": "gpt-5.4-mini"}


def judge_provider() -> str:
    if os.environ.get("ANTHROPIC_API_KEY"):
        return "anthropic"
    if os.environ.get("OPENAI_API_KEY"):
        return "openai"
    raise SystemExit("Set ANTHROPIC_API_KEY or OPENAI_API_KEY for the judge.")


def judge(provider: str, model: str, case: dict, answer: str) -> Verdict:
    prompt = (
        f"Question: {case['question']}\n\nExpected answer: {case['expected']}\n\n"
        f"Assistant's answer: {answer or '(empty)'}"
    )
    if provider == "anthropic":
        import anthropic

        response = anthropic.Anthropic().messages.parse(
            model=model,
            max_tokens=2000,
            system=JUDGE_PROMPT,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low"},
            output_format=Verdict,
        )
        parsed = response.parsed_output
    else:
        import openai

        completion = openai.OpenAI().chat.completions.parse(
            model=model,
            messages=[{"role": "system", "content": JUDGE_PROMPT}, {"role": "user", "content": prompt}],
            reasoning_effort="low",
            max_completion_tokens=2000,
            response_format=Verdict,
        )
        parsed = completion.choices[0].message.parsed
    return parsed or Verdict(reasoning="Judge returned no verdict.", verdict="incorrect")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--judge-model", default=os.environ.get("JUDGE_MODEL"))
    parser.add_argument("--limit", type=int, default=None, help="Only run the first N questions.")
    args = parser.parse_args()

    provider = judge_provider()
    judge_model = args.judge_model or JUDGE_DEFAULTS[provider]
    rows = []
    with httpx.Client(base_url=args.api, timeout=180) as client:
        ids = meeting_ids(client)
        for case in load_golden()[: args.limit]:
            result = ask(client, case["question"])
            if case["timestamps"]:
                cited_ok = any(covers(c, ids[case["meeting"]], case["timestamps"]) for c in result["citations"])
            else:
                cited_ok = not result["citations"]
            verdict = judge(provider, judge_model, case, result["answer"])
            rows.append(
                {
                    "id": case["id"],
                    "type": case["type"],
                    "verdict": verdict.verdict,
                    "citation_ok": cited_ok,
                    "reasoning": verdict.reasoning,
                    "answer": result["answer"],
                    "error": result["error"],
                    "latency_ms": result["done"].get("latency_ms"),
                    "input_tokens": result["done"].get("input_tokens"),
                    "output_tokens": result["done"].get("output_tokens"),
                    "tool_calls": len(result["done"].get("tool_calls", [])),
                }
            )
            mark = {"correct": "PASS", "partial": "PART"}.get(verdict.verdict, "FAIL")
            print(f"{mark} {case['id']} cite={'ok' if cited_ok else 'NO'}  {verdict.reasoning[:90]}")

    total = len(rows)
    latencies = sorted(r["latency_ms"] for r in rows if r["latency_ms"])
    print(f"\ncorrect: {sum(r['verdict'] == 'correct' for r in rows)}/{total}")
    print(f"partial: {sum(r['verdict'] == 'partial' for r in rows)}/{total}")
    print(f"citation covers the expected moment: {sum(r['citation_ok'] for r in rows)}/{total}")
    if latencies:
        print(f"median latency: {latencies[len(latencies) // 2] / 1000:.1f}s")

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "answers.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    main()
