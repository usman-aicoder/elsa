from app.ai.tools import (
    READ_TOOLS,
    WRITE_TOOLS,
    build_needle_style_tools,
    build_tools,
    to_elsa,
)


def test_both_styles_declare_nine_tools_with_the_same_reads():
    ours, theirs = build_tools(["groceries"]), build_needle_style_tools(["groceries"])
    assert len(ours) == len(theirs) == 9
    assert {t["name"] for t in ours} == WRITE_TOOLS | READ_TOOLS
    reads = lambda tools: [t for t in tools if t["name"] in READ_TOOLS]  # noqa: E731
    assert reads(ours) == reads(theirs)


def test_needle_style_category_is_an_enum_of_the_users_categories():
    tools = {t["name"]: t for t in build_needle_style_tools(["groceries", "eating out"])}
    category = tools["log_expense"]["parameters"]["properties"]["category"]
    assert category["enum"] == ["groceries", "eating out"]


def test_to_elsa_renames_tools_arguments_and_ungrounded_paths():
    response = {
        "type": "call",
        "confidence": 0.8,
        "function_calls": [
            {
                "name": "create_calendar_event",
                "arguments": {
                    "title": "dentist",
                    "start_time_human": "tomorrow at 9",
                    "location": "Odenplan",
                },
            },
            {
                "name": "create_reminder",
                "arguments": {"message": "call mum", "date_time_human": "6pm"},
            },
            {"name": "log_expense", "arguments": {"amount": 49, "merchant": "SL"}},
            {"name": "create_note", "arguments": {"text": "wifi on the fridge"}},
            {"name": "list_events", "arguments": {"range": "today"}},
        ],
        "validation": {"ungrounded": ["create_calendar_event.location"], "negation": False},
    }
    out = to_elsa(response)
    assert [c["name"] for c in out["function_calls"]] == [
        "add_event", "add_reminder", "log_expense", "add_note", "list_events",
    ]  # fmt: skip
    assert out["function_calls"][0]["arguments"] == {
        "title": "dentist", "when": "tomorrow at 9", "place": "Odenplan",
    }  # fmt: skip
    assert out["function_calls"][1]["arguments"] == {"text": "call mum", "when": "6pm"}
    assert out["function_calls"][2]["arguments"] == {"amount": 49, "note": "SL"}
    assert out["validation"] == {"ungrounded": ["add_event.place"], "negation": False}
    assert out["confidence"] == 0.8


def test_to_elsa_leaves_elsa_names_and_empty_responses_alone():
    response = {"type": "call", "function_calls": [{"name": "add_note",
                                                    "arguments": {"text": "x"}}]}  # fmt: skip
    assert to_elsa(response)["function_calls"] == response["function_calls"]
    assert to_elsa({"type": "none", "confidence": 0.1})["function_calls"] == []
