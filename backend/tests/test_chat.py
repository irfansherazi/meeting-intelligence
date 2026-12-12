"""The chat loop and its tools, driven by a scripted model and an in-memory library."""

import json

from app.chat.service import ChatService
from app.chat.tools import ChatTools
from app.llm.base import LLMError, TurnResult
from app.retrieval.search import HybridRetriever
from tests.fakes import HashEmbedder, InMemoryLibrary, ScriptedChatModel, make_chunk, text_turn, tool_turn

MEETING = "0b9f6f0e-1111-4222-8333-444455556666"
OTHER = "0b9f6f0e-9999-4222-8333-444455556666"


def build(turns, library=None, max_iterations=5):
    library = library or InMemoryLibrary([make_chunk(1), make_chunk(2)])
    model = ScriptedChatModel(turns)
    tools = ChatTools(library, HybridRetriever(library, HashEmbedder()), top_k=6)
    return ChatService(model, tools, library, max_tool_iterations=max_iterations), model, library


async def collect(service, question="What was decided?", history=None, **kwargs):
    return [event async for event in service.answer(question, history or [], **kwargs)]


def of_type(events, kind):
    return [e for e in events if e["type"] == kind]


async def test_search_then_answer_emits_events_in_order_and_saves_a_trace():
    service, _model, library = build(
        [
            tool_turn(("search_transcripts", {"query": "decision", "meeting_id": None, "speaker": None})),
            text_turn("SMS only [c1]."),
        ]
    )
    events = await collect(service)

    assert [e["type"] for e in events if e["type"] != "token"] == ["reset", "status", "citations", "done"]
    assert "".join(e["text"] for e in of_type(events, "token")).strip() == "SMS only [c1]."
    (citations,) = of_type(events, "citations")
    assert [c["id"] for c in citations["citations"]] == ["c1"]
    assert citations["invalid"] == []
    (done,) = of_type(events, "done")
    assert done["trace_id"] == "trace-1"
    assert done["input_tokens"] == 20 and done["output_tokens"] == 10

    (trace,) = library.traces
    assert trace["retrieved_ids"] == [1, 2]
    assert trace["cited_ids"] == [1]
    assert trace["tool_calls"][0]["name"] == "search_transcripts"


async def test_tool_results_go_back_in_one_user_message():
    service, model, _ = build(
        [
            tool_turn(
                ("search_transcripts", {"query": "budget", "meeting_id": None, "speaker": None}),
                ("list_decisions", {"meeting_id": None}),
            ),
            text_turn("Done."),
        ]
    )
    await collect(service)

    second_request = model.requests[1]["messages"]
    assert [m["role"] for m in second_request] == ["user", "assistant", "user"]
    results = second_request[-1]["content"]
    assert [r["tool_use_id"] for r in results] == ["call_0", "call_1"]
    assert all(r["type"] == "tool_result" and not r["is_error"] for r in results)


async def test_citation_the_model_never_retrieved_is_flagged_and_dropped():
    service, _, library = build(
        [
            tool_turn(("search_transcripts", {"query": "x", "meeting_id": None, "speaker": None})),
            text_turn("True [c1]. Invented [c42]."),
        ]
    )
    (citations,) = of_type(await collect(service), "citations")

    assert [c["id"] for c in citations["citations"]] == ["c1"]
    assert citations["invalid"] == ["c42"]
    assert library.traces[0]["invalid_citations"] == ["c42"]


async def test_ui_scope_overrides_the_meeting_the_model_asked_for():
    service, model, library = build(
        [tool_turn(("search_transcripts", {"query": "x", "meeting_id": OTHER, "speaker": None})), text_turn("ok")]
    )
    await collect(service, scope_meeting_id=MEETING, scope_title="Kickoff")

    assert {c["meeting_id"] for c in library.search_calls} == {MEETING}
    assert 'selected the meeting "Kickoff"' in model.requests[0]["system"]


async def test_bad_meeting_id_and_unknown_tool_become_error_results_not_crashes():
    service, model, _ = build(
        [
            tool_turn(
                ("list_action_items", {"meeting_id": "the kickoff", "owner": None}),
                ("drop_tables", {}),
                ("search_transcripts", {"query": 5}),
            ),
            text_turn("I could not find that."),
        ]
    )
    events = await collect(service)

    results = model.requests[1]["messages"][-1]["content"]
    assert [r["is_error"] for r in results] == [True, True, True]
    assert "list_meetings" in results[0]["content"]
    assert of_type(events, "done")


async def test_loop_is_bounded_and_last_iteration_disables_tools():
    search = ("search_transcripts", {"query": "again", "meeting_id": None, "speaker": None})
    service, model, _ = build([tool_turn(search), tool_turn(search), text_turn("Best I have.")], max_iterations=3)
    events = await collect(service)

    assert [r["allow_tools"] for r in model.requests] == [True, True, False]
    assert of_type(events, "done")


async def test_history_is_trimmed_and_question_comes_last():
    history = [{"role": "user" if i % 2 == 0 else "assistant", "content": f"m{i}"} for i in range(20)]
    service, model, _ = build([text_turn("Hello.")])
    await collect(service, question="Latest?", history=history)

    sent = model.requests[0]["messages"]
    assert len(sent) == 9
    assert sent[0]["content"] == "m12" and sent[-1] == {"role": "user", "content": "Latest?"}


async def test_model_failure_becomes_a_single_error_event():
    service, _, library = build([LLMError("The model is rate limited right now.", retryable=True)])
    events = await collect(service)

    assert events == [{"type": "error", "message": "The model is rate limited right now."}]
    assert library.traces == []


async def test_refusal_is_reported_not_rendered_as_an_answer():
    refusal = TurnResult(content=[], text="", stop_reason="refusal")
    service, _, _ = build([refusal])
    events = await collect(service)

    assert [e["type"] for e in events] == ["error"]


async def test_action_items_tool_returns_sources_that_can_be_cited():
    library = InMemoryLibrary(
        [make_chunk(5)],
        insights=[
            {
                "kind": "action_item",
                "text": "Send the leaflet.",
                "owner": "Laura Chen",
                "due": "Oct 9",
                "start_seconds": 689,
                "chunk_id": 5,
                "meeting_title": "Discovery",
                "meeting_date": None,
            }
        ],
    )
    tools = ChatTools(library, HybridRetriever(library, HashEmbedder()))
    outcome = await tools.execute("list_action_items", {"meeting_id": None, "owner": "Laura"}, None)

    (item,) = json.loads(outcome.content)["action_items"]
    assert item == {
        "task": "Send the leaflet.",
        "owner": "Laura Chen",
        "due": "Oct 9",
        "meeting": "Discovery",
        "date": None,
        "time": "11:29",
        "source": "c5",
    }
    assert outcome.chunk_ids == [5]
    assert library.search_calls[-1]["owner"] == "Laura"
