from datetime import date

import pytest

from app.ai.context import build_context
from app.services.profile import upcoming_dates
from app.storage.circles import Person, insert_in_section, parse_circles, person_line
from app.storage.profile import FamilyMember, Profile
from tests.conftest import make_client, ollama_up
from tests.test_data_api import NOW, detail

SAMPLE = """# Circles
## Circles
- c-1a2b | Family | 1
- c-3c4d | Friends | 2
## People
- p-7a8b | Sara Khan | 1990-05-12 | +46 70 123 45 67 | c-1a2b c-3c4d | Loves tulips
- p-9c0d | Omar | 05-28 | | c-3c4d
- p-e1f2 | Lena Berg
- p-0000 | Bad Day | 1990-02-30
- p-1111 | Ghost | | | c-ffff
- nonsense
"""


@pytest.fixture
def api(data_dir):
    (data_dir / "circles.md").unlink()  # start as on a Pi that has never opened Circles
    with make_client(ollama_up, data_dir=data_dir, clock=lambda: NOW) as c:
        yield c


def ids(api) -> dict[str, str]:
    """Circle name -> id."""
    return {c["name"]: c["id"] for c in api.get("/api/circles").json()["circles"]}


# --- the file -----------------------------------------------------------------------


def test_parse_keeps_good_lines_and_warns_about_bad_ones():
    data, warnings = parse_circles(SAMPLE)
    assert [c.name for c in data.circles] == ["Family", "Friends"]
    assert [p.name for p in data.people] == ["Sara Khan", "Omar", "Lena Berg", "Ghost"]
    sara, omar, lena, ghost = data.people
    assert sara.circles == ["c-1a2b", "c-3c4d"] and sara.note == "Loves tulips"
    assert omar.birthday == "05-28" and omar.phone == ""
    assert lena.circles == [] and lena.birthday == ""
    assert ghost.circles == []  # unknown circle dropped, with a warning
    reasons = " ".join(w.reason for w in warnings)
    assert len(warnings) == 3
    assert "day is out of range" in reasons and "does not exist" in reasons


def test_person_line_round_trips():
    data, _ = parse_circles(SAMPLE)
    for p in data.people:
        again, warnings = parse_circles(
            "## Circles\n- c-1a2b | Family | 1\n- c-3c4d | Friends | 2\n## People\n"
            + person_line(p)
        )
        assert not warnings and again.people == [p]
    assert person_line(data.people[2]) == "- p-e1f2 | Lena Berg"


def test_new_lines_go_at_the_end_of_their_section():
    lines = ["# Circles", "## Circles", "- c-1a2b | A | 1", "", "## People", "- p-7a8b | X"]
    assert insert_in_section(lines, "## Circles", "NEW")[2:4] == ["- c-1a2b | A | 1", "NEW"]
    assert insert_in_section(lines, "## People", "NEW")[-1] == "NEW"
    assert insert_in_section(["# Circles"], "## People", "NEW") == ["# Circles", "## People", "NEW"]


def test_sample_file_reads_cleanly(data_dir):
    data, warnings = parse_circles((data_dir / "circles.md").read_text("utf-8"))
    assert warnings == []
    assert len(data.circles) == 3 and len(data.people) == 3


# --- first use ----------------------------------------------------------------------


def test_first_use_creates_three_circles_and_imports_the_family(api, data_dir):
    (data_dir / "profile.md").write_text(
        "# Profile\n## Family\n- Sara | wife | 1990-11-02\n- Adam | son |\n", "utf-8"
    )
    body = api.get("/api/circles").json()
    assert [(c["name"], c["slot"], c["count"]) for c in body["circles"]] == [
        ("Family", 1, 2),
        ("Friends", 2, 0),
        ("Colleagues", 3, 0),
    ]
    people = {p["name"]: p for p in body["people"]}
    assert people["Sara"]["birthday"] == "1990-11-02" and people["Sara"]["note"] == "Wife"
    assert people["Adam"]["birthday"] == ""
    # A second visit changes nothing.
    text = (data_dir / "circles.md").read_text("utf-8")
    assert api.get("/api/circles").json() == body
    assert (data_dir / "circles.md").read_text("utf-8") == text


# --- circles ------------------------------------------------------------------------


def test_add_rename_and_the_five_circle_limit(api):
    family = ids(api)["Family"]
    made = api.post("/api/circles", json={"name": " Cricket   club "})
    assert made.status_code == 201
    assert made.json()["name"] == "Cricket club" and made.json()["slot"] == 4
    assert api.post("/api/circles", json={"name": "family"}).status_code == 409
    assert api.post("/api/circles", json={"name": "Neighbours"}).status_code == 201
    sixth = api.post("/api/circles", json={"name": "Gym"})
    assert sixth.status_code == 409 and "at most 5" in detail(sixth)
    assert api.put(f"/api/circles/{family}", json={"name": "Home"}).json()["name"] == "Home"
    assert api.put(f"/api/circles/{family}", json={"name": "Friends"}).status_code == 409
    assert api.post("/api/circles", json={"name": "a | b"}).status_code == 422
    assert api.put("/api/circles/c-0000", json={"name": "X"}).status_code == 404


def test_removing_a_circle_keeps_its_people_and_its_slot_is_reused(api):
    c = ids(api)
    both = [c["Family"], c["Friends"]]
    p = api.post("/api/people", json={"name": "Sara", "circles": both}).json()
    assert api.delete(f"/api/circles/{c['Family']}").status_code == 204
    body = api.get("/api/circles").json()
    assert [x["name"] for x in body["circles"]] == ["Friends", "Colleagues"]
    assert body["people"][0]["id"] == p["id"]
    assert body["people"][0]["circles"] == [c["Friends"]]
    assert api.post("/api/circles", json={"name": "Family"}).json()["slot"] == 1


# --- people -------------------------------------------------------------------------


def test_person_round_trip(api, data_dir):
    friends = ids(api)["Friends"]
    new = {
        "name": "Omar",
        "birthday": "05-28",
        "phone": "+46 (0)73-555 01 02",
        "circles": [friends, friends],
        "note": "Plays\ncricket",
    }
    made = api.post("/api/people", json=new)
    assert made.status_code == 201
    omar = made.json()
    assert omar["circles"] == [friends] and omar["note"] == "Plays cricket"
    assert f"| Omar | 05-28 | +46 (0)73-555 01 02 | {friends} | Plays cricket" in (
        data_dir / "circles.md"
    ).read_text("utf-8")
    edited = api.put(f"/api/people/{omar['id']}", json={**new, "birthday": "1986-05-28"})
    assert edited.json()["birthday"] == "1986-05-28"
    counts = {c["name"]: c["count"] for c in api.get("/api/circles").json()["circles"]}
    assert counts["Friends"] == 1
    assert api.delete(f"/api/people/{omar['id']}").status_code == 204
    assert api.get("/api/circles").json()["people"] == []
    assert api.delete(f"/api/people/{omar['id']}").status_code == 404


def test_membership_add_and_remove(api):
    c = ids(api)
    p = api.post("/api/people", json={"name": "Lena"}).json()
    url = f"/api/people/{p['id']}/circles"
    assert api.put(url, json={"add": c["Colleagues"]}).json()["circles"] == [c["Colleagues"]]
    assert api.put(url, json={"add": c["Colleagues"]}).json()["circles"] == [c["Colleagues"]]
    assert api.put(url, json={"add": c["Friends"]}).json()["circles"] == [
        c["Colleagues"],
        c["Friends"],
    ]
    assert api.put(url, json={"remove": c["Colleagues"]}).json()["circles"] == [c["Friends"]]
    assert api.put(url, json={"add": "c-0000"}).status_code == 404


@pytest.mark.parametrize(
    "bad",
    [
        {"name": ""},
        {"name": "A | B"},
        {"name": "Sara", "birthday": "1990-02-30"},
        {"name": "Sara", "birthday": "12/05"},
        {"name": "Sara", "birthday": "2027-01-01"},
        {"name": "Sara", "phone": "call me"},
        {"name": "Sara", "circles": ["c-0000"]},
        {"name": "Sara", "note": "x" * 201},
    ],
)
def test_bad_people_are_refused(api, bad):
    assert api.post("/api/people", json=bad).status_code == 422


# --- birthdays and Qwen -------------------------------------------------------------


def test_birthdays_from_circles_without_duplicates():
    profile = Profile(family=[FamilyMember(name="Sara", birthday=date(1990, 11, 2)),
                              FamilyMember(name="Adam", birthday=date(2015, 11, 9))])  # fmt: skip
    people = [
        Person(id="p-0001", name="sara", birthday="1990-11-02"),
        Person(id="p-0002", name="Omar", birthday="11-05"),
        Person(id="p-0003", name="Lena"),
    ]
    got = upcoming_dates(profile, date(2026, 10, 31), people=people)
    assert [(u.label, u.days, u.turns) for u in got] == [
        ("sara's birthday", 2, 36),
        ("Omar's birthday", 5, None),
        ("Adam's birthday", 9, 11),
    ]


def test_dashboard_shows_circle_birthdays(api):
    api.post("/api/people", json={"name": "Omar", "birthday": "11-05"})
    dates = api.get("/api/dashboard").json()["important_dates"]
    assert {
        "label": "Omar's birthday",
        "date": "2026-11-05",
        "days": 6,
        "turns": None,
        "category": "",
        "people": [],
    } in dates


def test_qwen_facts_have_names_and_birthdays_but_no_phone_or_note(api):
    friends = ids(api)["Friends"]
    person = {"name": "Omar", "birthday": "1986-05-28", "phone": "0735550102",
              "note": "Secret plan", "circles": [friends]}  # fmt: skip
    api.post("/api/people", json=person)
    facts = build_context(api.app.state.store, NOW, "SEK")
    assert "- Omar (Friends), born 28 May 1986" in facts
    assert "0735550102" not in facts and "Secret plan" not in facts
