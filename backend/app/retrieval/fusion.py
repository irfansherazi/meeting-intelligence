"""Reciprocal rank fusion: merge ranked id lists without comparing raw scores."""


def reciprocal_rank_fusion(rankings: list[list[int]], k: int = 60) -> list[tuple[int, float]]:
    """Return (id, fused score) sorted best first.

    Each list contributes 1 / (k + rank) for every id it contains. Vector
    distances and keyword ranks live on different scales, so fusing by rank
    avoids having to normalise them against each other.
    """
    scores: dict[int, float] = {}
    for ranking in rankings:
        for rank, item_id in enumerate(ranking, start=1):
            scores[item_id] = scores.get(item_id, 0.0) + 1.0 / (k + rank)
    return sorted(scores.items(), key=lambda pair: (-pair[1], pair[0]))
