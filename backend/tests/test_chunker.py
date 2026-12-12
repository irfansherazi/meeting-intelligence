import itertools

from app.domain import Utterance
from app.ingest.chunker import chunk_utterances


def _utterances(count: int, words_each: int = 10) -> list[Utterance]:
    return [Utterance(i, f"Speaker{i % 2}", i * 30, " ".join([f"w{i}"] * words_each)) for i in range(count)]


def test_empty_input_gives_no_chunks():
    assert chunk_utterances([]) == []


def test_short_meeting_is_one_chunk():
    chunks = chunk_utterances(_utterances(3), target_words=180)
    assert len(chunks) == 1
    assert chunks[0].start_seconds == 0
    assert chunks[0].speakers == ["Speaker0", "Speaker1"]
    assert chunks[0].text.splitlines()[0] == "[00:00] Speaker0: " + " ".join(["w0"] * 10)


def test_chunks_never_split_an_utterance_and_respect_the_target():
    chunks = chunk_utterances(_utterances(20), target_words=35, overlap_utterances=0)
    for chunk in chunks:
        lines = chunk.text.splitlines()
        assert all(line.startswith("[") for line in lines)
        assert len(lines) <= 3  # 3 x 10 words fits in 35, a 4th would not
    assert all(len(c.text.splitlines()) == 3 for c in chunks[:-1])
    assert sum(len(c.text.splitlines()) for c in chunks) >= 20


def test_overlap_repeats_the_last_utterance_of_the_previous_chunk():
    chunks = chunk_utterances(_utterances(10), target_words=30, overlap_utterances=1)
    for previous, current in itertools.pairwise(chunks):
        assert previous.text.splitlines()[-1] == current.text.splitlines()[0]


def test_every_utterance_is_covered_even_with_large_overlap():
    utterances = _utterances(12)
    chunks = chunk_utterances(utterances, target_words=20, overlap_utterances=5)
    joined = "\n".join(c.text for c in chunks)
    assert all(f"w{u.index} " in joined for u in utterances)
    assert len(chunks) <= len(utterances)  # forward progress, no infinite loop


def test_end_time_is_the_start_of_the_next_chunk():
    chunks = chunk_utterances(_utterances(6), target_words=20, overlap_utterances=0)
    assert [c.start_seconds for c in chunks] == [0, 60, 120]
    assert [c.end_seconds for c in chunks] == [60, 120, 150]


def test_a_single_very_long_turn_is_split_on_sentences():
    monologue = Utterance(0, "Ana", 5, " ".join(f"Sentence number {i} has six words." for i in range(30)))
    chunks = chunk_utterances([monologue], target_words=40, overlap_utterances=0)
    assert len(chunks) > 1
    assert all(len(c.text.split()) <= 40 + 3 for c in chunks)  # +3 for the "[00:05] Ana:" prefix
    assert all(c.speakers == ["Ana"] and c.start_seconds == 5 for c in chunks)
