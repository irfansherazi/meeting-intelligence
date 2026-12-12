from datetime import date

import pytest

from app.ingest.parser import TranscriptParseError, parse_transcript


def test_parses_headers_and_bracketed_lines():
    transcript = parse_transcript(
        "Title: Weekly sync\nDate: 2026-11-03\nParticipants: Ana Ruiz, Ben Cho\n\n"
        "[00:00:05] Ana Ruiz: Morning all.\n[00:01:10] Ben Cho: Hi Ana."
    )
    assert transcript.title == "Weekly sync"
    assert transcript.meeting_date == date(2026, 11, 3)
    assert transcript.participants == ["Ana Ruiz", "Ben Cho"]
    assert [(u.speaker, u.start_seconds, u.text) for u in transcript.utterances] == [
        ("Ana Ruiz", 5, "Morning all."),
        ("Ben Cho", 70, "Hi Ana."),
    ]
    assert transcript.duration_seconds == 70


@pytest.mark.parametrize(
    "line",
    ["[02:15] Ana: Budget is approved.", "00:02:15 Ana: Budget is approved.", "Ana (02:15): Budget is approved."],
)
def test_accepts_common_line_shapes(line):
    (utterance,) = parse_transcript(line).utterances
    assert (utterance.speaker, utterance.start_seconds, utterance.text) == ("Ana", 135, "Budget is approved.")


def test_wrapped_lines_continue_the_previous_utterance():
    transcript = parse_transcript("[00:05] Ana: First part\nand the rest of it.\n[00:20] Ben: Next.")
    assert transcript.utterances[0].text == "First part and the rest of it."
    assert len(transcript.utterances) == 2


def test_colons_inside_speech_do_not_confuse_the_speaker():
    (utterance,) = parse_transcript("[00:05] Ana: Decision: we ship at 10:30 on Friday.").utterances
    assert utterance.speaker == "Ana"
    assert utterance.text == "Decision: we ship at 10:30 on Friday."


def test_participants_fall_back_to_speakers_in_order():
    transcript = parse_transcript("[00:05] Ben: Hi.\n[00:09] Ana: Hello.\n[00:12] Ben: Shall we start?")
    assert transcript.participants == ["Ben", "Ana"]


def test_bad_date_is_ignored_not_fatal():
    assert parse_transcript("Date: next Tuesday\n[00:05] Ana: Hi.").meeting_date is None


@pytest.mark.parametrize("raw", ["", "Just some prose with no structure.", "Title: Empty\nDate: 2026-01-01"])
def test_rejects_text_without_utterances(raw):
    with pytest.raises(TranscriptParseError):
        parse_transcript(raw)
