from app.chat.citations import extract_citation_ids, validate_citations
from app.retrieval.fusion import reciprocal_rank_fusion


def test_item_in_both_lists_beats_item_top_of_one():
    fused = reciprocal_rank_fusion([[1, 2, 3], [4, 2, 5]], k=60)
    assert fused[0][0] == 2
    assert {item for item, _ in fused} == {1, 2, 3, 4, 5}


def test_fusion_is_deterministic_on_ties():
    assert [i for i, _ in reciprocal_rank_fusion([[7], [3]])] == [3, 7]


def test_fusion_of_nothing_is_empty():
    assert reciprocal_rank_fusion([]) == []
    assert reciprocal_rank_fusion([[], []]) == []


def test_extracts_single_and_grouped_markers_in_order():
    text = "Budget is $180k [c12]. Go-live is January 12 [c3, c12] and [c7;c8]. Not a marker: [see notes]."
    assert extract_citation_ids(text) == [12, 3, 7, 8]


def test_validation_separates_retrieved_from_invented():
    valid, invalid = validate_citations("A [c1]. B [c99]. C [c2].", retrieved_ids={1, 2, 3})
    assert valid == [1, 2]
    assert invalid == ["c99"]
