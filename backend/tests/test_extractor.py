from app.ingest.extractor import ActionItemPayload, DecisionPayload, InsightsPayload, to_insights


def test_converts_and_sanitises_model_output():
    payload = InsightsPayload(
        summary="  Planned the pilot.  ",
        topics=["Pilot", " ", "Budget"],
        decisions=[
            DecisionPayload(decision="Use SMS.", timestamp="05:36"),
            DecisionPayload(decision="   ", timestamp="01:00"),
        ],
        action_items=[
            ActionItemPayload(task="Send the leaflet.", owner=" Laura Chen ", due="", timestamp="[00:11:29]"),
            ActionItemPayload(task="Book the test.", owner=None, due="Dec 14", timestamp="99:59:59"),
            ActionItemPayload(task="Check status.", owner=None, due=None, timestamp="around noon"),
        ],
    )
    insights = to_insights(payload, duration_seconds=800)

    assert insights.summary == "Planned the pilot."
    assert insights.topics == ["Pilot", "Budget"]
    assert [(d.text, d.start_seconds) for d in insights.decisions] == [("Use SMS.", 336)]
    first, second, third = insights.action_items
    assert (first.owner, first.due, first.start_seconds) == ("Laura Chen", None, 689)
    assert second.start_seconds == 800  # clamped to the meeting length
    assert third.start_seconds == 0  # unparseable timestamp falls back to the start
