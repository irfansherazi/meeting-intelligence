"""Find citation markers in an answer and check them against what was retrieved."""

import re

_MARKER = re.compile(r"\[(c\d+(?:\s*[,;]\s*c\d+)*)\]")


def extract_citation_ids(text: str) -> list[int]:
    """Chunk ids cited in `text`, in first-appearance order. Handles [c1] and [c1, c2]."""
    seen: dict[int, None] = {}
    for match in _MARKER.finditer(text):
        for token in re.split(r"[,;]", match.group(1)):
            seen.setdefault(int(token.strip()[1:]), None)
    return list(seen)


def validate_citations(text: str, retrieved_ids: set[int]) -> tuple[list[int], list[str]]:
    """Split cited ids into those a tool returned this turn and those it did not.

    A citation the model never retrieved cannot be trusted, so the caller drops
    it from the rendered answer and records it in the trace.
    """
    cited = extract_citation_ids(text)
    valid = [chunk_id for chunk_id in cited if chunk_id in retrieved_ids]
    invalid = [f"c{chunk_id}" for chunk_id in cited if chunk_id not in retrieved_ids]
    return valid, invalid
