import pytest

from app.ai.guard import is_question, unsupported


@pytest.mark.parametrize(
    ("text", "reason"),
    [
        ("Delete the dentist appointment", "edit_or_delete"),
        ("Remove my last expense", "edit_or_delete"),
        ("Change the car service to 11:00", "edit_or_delete"),
        ("please cancel padel on Sunday", "edit_or_delete"),
        ("Can you move dinner to 8", "edit_or_delete"),
        ("reschedule the dentist", "edit_or_delete"),
        ("Don't remind me about the plumber", "negation"),
        ("Don’t remind me about the plumber", "negation"),
        ("dont add that", "negation"),
        ("Do not add lunch tomorrow to my calendar", "negation"),
        ("Never remind me about the water bill", "negation"),
        ("Stop reminding me to stretch", "negation"),
    ],
)
def test_refused_before_needle(text, reason):
    assert unsupported(text) == reason


@pytest.mark.parametrize(
    "text",
    [
        "Remind me tomorrow at 8 to change the oil",
        "Add dentist tomorrow at 9 at Odenplan",
        "Note that the plumber will remove the old sink",
        "Don't forget to remind me at 6pm to call mum",
        "Movie night on Friday at 20:00",
        "Remember that the guest wifi password is on the fridge",
        "Spent 320 at the pharmacy",
        "Updates from the school come on Friday",
        "",
    ],
)
def test_normal_sentences_pass(text):
    assert unsupported(text) is None


@pytest.mark.parametrize(
    ("text", "question"),
    [
        ("how much this month?", True),
        ("What do I have on Friday", True),
        ("any plans tomorrow", True),
        ("did I pay the plumber", True),
        ("dentist tomorrow at 9", False),
        ("spent 49 on the bus", False),
        ("blah blah", False),
    ],
)
def test_is_question(text, question):
    assert is_question(text) is question
