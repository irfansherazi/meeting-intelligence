"""Retrieval quality without the model: does the right passage come back, and how high?

    uv run python -m evals.retrieval_eval --api http://localhost:8000

Compares vector-only, keyword-only and hybrid search on the golden questions.
No API key needed, so this can run in CI against a seeded stack.
"""

import argparse
import json

import httpx

from evals.common import RESULTS, covers, load_golden, meeting_ids

MODES = ("vector", "keyword", "hybrid")
K = 6


def first_hit_rank(client: httpx.Client, case: dict, meeting_id: str, mode: str) -> int | None:
    body = {"query": case["question"], "top_k": K, "mode": mode}
    results = client.post("/api/search", json=body).raise_for_status().json()["results"]
    for rank, chunk in enumerate(results, start=1):
        if covers(chunk, meeting_id, case["timestamps"]):
            return rank
    return None


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--api", default="http://localhost:8000")
    parser.add_argument("--min-hit-rate", type=float, default=0.0, help="Fail if hybrid hit@6 is below this.")
    args = parser.parse_args()

    cases = [c for c in load_golden() if c["timestamps"]]
    with httpx.Client(base_url=args.api, timeout=30) as client:
        ids = meeting_ids(client)
        missing = {c["meeting"] for c in cases} - set(ids)
        if missing:
            raise SystemExit(f"Load the sample meetings first. Missing: {sorted(missing)}")
        ranks = {mode: {c["id"]: first_hit_rank(client, c, ids[c["meeting"]], mode) for c in cases} for mode in MODES}

    print(f"{len(cases)} questions, top {K} passages\n")
    print(f"{'mode':<9}{'hit@1':>7}{'hit@3':>7}{'hit@6':>7}{'MRR':>7}")
    summary = {}
    for mode in MODES:
        values = list(ranks[mode].values())
        row = {
            "hit@1": sum(r == 1 for r in values) / len(values),
            "hit@3": sum(r is not None and r <= 3 for r in values) / len(values),
            "hit@6": sum(r is not None for r in values) / len(values),
            "mrr": sum(1 / r for r in values if r) / len(values),
        }
        summary[mode] = row
        print(f"{mode:<9}{row['hit@1']:>7.2f}{row['hit@3']:>7.2f}{row['hit@6']:>7.2f}{row['mrr']:>7.2f}")

    print("\nFirst relevant rank per question (- means not in the top 6):")
    for case in cases:
        cells = "  ".join(f"{mode}={ranks[mode][case['id']] or '-'}" for mode in MODES)
        print(f"  {case['id']} [{case['type']:<13}] {cells}  {case['question'][:60]}")

    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "retrieval.json").write_text(json.dumps({"summary": summary, "ranks": ranks}, indent=2))

    if summary["hybrid"]["hit@6"] < args.min_hit_rate:
        raise SystemExit(f"hybrid hit@6 {summary['hybrid']['hit@6']:.2f} is below {args.min_hit_rate}")


if __name__ == "__main__":
    main()
