"""Demo data: a made-up family (Alex, Sara and Mia) with a few weeks of life, dated around
today, so Elsa looks lived-in for a first look, screenshots and talks.

    python scripts/demo_data.py ~/elsa-demo            # write the demo folder
    APP_DATA_DIR=~/elsa-demo uvicorn app.main:app       # run Elsa on it

It only ever writes into the folder you name, and refuses one that already has data in it,
so it never touches your own data (~/elsa-data by default). To remove the demo, delete the
folder: `python scripts/demo_data.py ~/elsa-demo --remove` does that, after checking it is a
demo folder (it has the .elsa-demo marker this script writes).
"""

import argparse
import json
import random
import shutil
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

MARKER = ".elsa-demo"
SAMPLE = Path(__file__).resolve().parents[2] / "data-sample"


def ids(prefix: str):
    seen: set[str] = set()
    rng = random.Random(prefix)
    while True:
        value = f"{prefix}-{rng.randrange(16**4):04x}"
        if value not in seen:
            seen.add(value)
            yield value


def monday(day: date) -> date:
    return day - timedelta(days=day.weekday())


def write(folder: Path, today: date, currency: str = "SEK") -> None:
    rng = random.Random(7)
    d = lambda n: today + timedelta(days=n)  # noqa: E731
    iso = lambda n: d(n).isoformat()  # noqa: E731
    week = monday(today)

    e = ids("e")
    calendar = ["# Calendar",
        f"- {next(e)} | {iso(0)} | 09:00-09:45 | Dentist | Odenplan",
        f"- {next(e)} | {iso(0)} | 18:30 | Padel with Omar | Kungsholmen",
        f"- {next(e)} | {iso(1)} | 08:15 | Drop Mia at school | School",
        f"- {next(e)} | {iso(1)} | 12:00-13:00 | Lunch with the team | Office",
        f"- {next(e)} | {iso(2)} | 17:00-18:00 | Parent meeting | School",
        f"- {next(e)} | {iso(3)} | 10:00-11:30 | Car service | Solna",
        f"- {next(e)} | {iso(4)} | 19:00 | Dinner with Lena and Tom | Södermalm",
        f"- {next(e)} | {iso(5)} | all-day | Mia's swimming gala |",
        f"- {next(e)} | {iso(9)} | 14:00-15:00 | Sara's yoga class | Studio",
        f"- {next(e)} | {iso(12)} | all-day | Trip to Gothenburg |",
        f"- {next(e)} | {iso(-2)} | 11:00 | Haircut | Centrum",
    ]  # fmt: skip

    r = ids("r")
    reminders = ["# Reminders",
        f"- {next(r)} | {iso(0)} 18:00 | open | Call the plumber",
        f"- {next(r)} | {iso(1)} | open | Pay the electricity bill",
        f"- {next(r)} | {iso(2)} 07:30 | open | Pack Mia's swimming bag",
        f"- {next(r)} | daily 08:00 | open | Water the plants",
        f"- {next(r)} | weekly fri 07:30 | open | Put out the recycling",
        f"- {next(r)} | weekly sun 19:00 | open | Plan the week",
        f"- {next(r)} | {iso(-1)} | done {iso(-1)} | Return the library books",
    ]  # fmt: skip

    x = ids("x")
    expenses = ["# Expenses"]
    shops = ["ICA", "Lidl", "Coop", "Willys"]
    for n in range(-34, 1):
        if n % 3 == 0:
            amount = rng.randrange(180, 720) + rng.choice([0, 0.5, 0.9])
            expenses.append(f"- {next(x)} | {iso(n)} | {amount:.2f} | {currency} | groceries | "
                            f"{rng.choice(shops)}")  # fmt: skip
        if n % 7 == 1:
            expenses.append(f"- {next(x)} | {iso(n)} | 49.00 | {currency} | transport | Bus ticket")
        if n % 9 == 4:
            expenses.append(f"- {next(x)} | {iso(n)} | {rng.randrange(95, 260)}.00 | {currency} | "
                            "eating out | Lunch")  # fmt: skip
    expenses += [
        f"- {next(x)} | {iso(-20)} | 1250.00 | {currency} | home | New shelves",
        f"- {next(x)} | {iso(-12)} | 320.00 | {currency} | health | Pharmacy",
        f"- {next(x)} | {iso(-6)} | 199.00 | {currency} | other | Phone case",
    ]

    n_ = ids("n")
    notes = ["# Notes",
        f"- {next(n_)} | {iso(-3)} 14:05 | Wi-Fi password for guests is on the fridge",
        f"- {next(n_)} | {iso(-2)} 20:15 | Mia's shoe size is 32",
        f"- {next(n_)} | {iso(-1)} 09:30 | Gift idea for Sara: a yoga mat",
    ]  # fmt: skip

    circles = ["# Circles", "## Circles", "- c-1a2b | Family | 1", "- c-3c4d | Friends | 2",
               "- c-5e6f | Colleagues | 3", "## People",
               f"- p-7a8b | Sara | 1990-{d(6):%m-%d} | +46 70 000 00 01 | c-1a2b | Loves tulips",
               "- p-9c0d | Mia | 2017-05-12 | | c-1a2b | Swimming on Saturdays",
               "- p-a1b2 | Omar | 05-28 | +46 70 000 00 02 | c-3c4d | Padel partner",
               "- p-c3d4 | Lena | | | c-5e6f | Team lead",
               "- p-e5f6 | Tom | 11-03 | | c-3c4d |",
               "## Events"]  # fmt: skip

    profile = ["# Profile", "## Family", "- Alex | me | 1986-03-02", "- Sara | wife | 1990-"
               f"{d(6):%m-%d}", "- Mia | daughter | 2017-05-12", "## Monthly budget",
               "- 15000.00", "## Important dates", f"- {d(20):%m-%d} | Wedding anniversary | 2014",
               "## Notes", "- We eat vegetarian on Mondays"]  # fmt: skip

    foods = [
        ("f-0b01", "Oatmeal with berries", "breakfast", 350),
        ("f-0b02", "Paratha with omelette", "breakfast", 560),
        ("f-0b03", "Yoghurt with granola", "breakfast", 330),
        ("f-0c01", "Chicken wrap", "lunch", 520),
        ("f-0c02", "Daal and rice", "lunch dinner", 550),
        ("f-0c03", "Lentil soup", "lunch dinner", 380),
        ("f-0d01", "Chicken biryani", "dinner", 650),
        ("f-0d02", "Salmon with potatoes", "dinner", 600),
        ("f-0d03", "Friday tacos", "dinner", 620),
        ("f-0d04", "Vegetable pasta", "dinner", 540),
    ]
    food = ["# Food", "## Diet", "- calories: 2000", "## Foods"]
    food += [f"- {i} | {name} | {meals} | {kcal}" for i, name, meals, kcal in foods]
    food.append("## Plan")
    breakfasts, lunches = ["f-0b01", "f-0b02", "f-0b03"], ["f-0c01", "f-0c02", "f-0c03"]
    dinners = ["f-0d04", "f-0d01", "f-0c03", "f-0d02", "f-0d03", "f-0d01", "f-0c02"]
    for k in range(7):
        day = week + timedelta(days=k)
        food.append(f"- {day.isoformat()} | {breakfasts[k % 3]} | {lunches[k % 3]} | {dinners[k]}")

    h = ids("h")
    health = ["# Health", "## Goals", "- Alex | calories | 2200", f"- Alex | weight | 78 | "
              f"{d(90).isoformat()}", "- Alex | steps | 8000", "- Alex | water | 8",
              "- Sara | calories | 1800", "- Sara | activity | 30", "- Sara | sugar | 4.0-7.0",
              "## Log"]  # fmt: skip
    weight = 82.4
    for n in range(-13, 1):
        day = d(n)
        weight -= rng.choice([0, 0.1, 0.2])
        health.append(f"- {next(h)} | {day} 07:40 | Alex | weight | {weight:.1f} |")
        health.append(f"- {next(h)} | {day} 13:00 | Alex | calories | {rng.randrange(520, 760)} "
                      f"| lunch")  # fmt: skip
        health.append(f"- {next(h)} | {day} 21:00 | Alex | steps | {rng.randrange(5200, 11800)} |")
        health.append(f"- {next(h)} | {day} 20:00 | Alex | water | {rng.randrange(5, 9)} |")
        health.append(f"- {next(h)} | {day} 07:15 | Sara | sugar | {rng.randrange(48, 66) / 10} "
                      f"| fasting")  # fmt: skip
        health.append(f"- {next(h)} | {day} 18:00 | Sara | activity | {rng.randrange(15, 50)} "
                      f"| walk")  # fmt: skip
    health += ["## About", "- Alex | height | 178", "- Alex | sex | male", "- Alex | born | 1986",
               "- Alex | level | light", "- Sara | height | 165", "- Sara | sex | female",
               "- Sara | born | 1990", "- Sara | level | active"]  # fmt: skip

    g = ids("g")
    grocery = ["# Groceries", f"- {next(g)} | item | Milk | 2 | open | added by you",
               f"- {next(g)} | item | Eggs | 1 | open | added by you",
               f"- {next(g)} | item | Basmati rice | 1 | open | for the food plan",
               f"- {next(g)} | item | Bananas | 1 | done | added by you",
               f"- {next(g)} | always | Milk | weekly"]  # fmt: skip

    files = {"calendar.md": calendar, "reminders.md": reminders, "expenses.md": expenses,
             "notes.md": notes, "circles.md": circles, "profile.md": profile, "food.md": food,
             "health.md": health, "grocery.md": grocery}  # fmt: skip
    for name, lines in files.items():
        (folder / name).write_text("\n".join(lines) + "\n", encoding="utf-8")
    # No real news feeds in the demo (screenshots should not carry today's headlines): the
    # ticker shows a few made-up items, clearly marked, until you add feeds in Settings.
    sample = (SAMPLE / "preferences.md").read_text(encoding="utf-8")
    preferences = sample.split("## News feeds")[0] + "## News feeds\n"
    (folder / "preferences.md").write_text(preferences, encoding="utf-8")
    now = datetime.now().astimezone()
    link = "https://github.com/usman-aicoder/elsa"
    news = [
        (
            "Demo news: add your own news feeds in Settings → News",
            "These headlines are made up for the demo.",
        ),
        ("Demo news: the city library opens on Sundays this winter", "A made-up local story."),
        ("Demo news: a sunny weekend is on the way", "A made-up weather story."),
        ("Demo news: the school swimming gala is on Saturday", "A made-up family story."),
    ]
    (folder / "cache").mkdir(exist_ok=True)
    (folder / "cache" / "news.json").write_text(json.dumps({
        "fetched_at": now.isoformat(), "stale": False, "errors": [],
        "items": [{"title": t, "summary": s, "link": link, "source": "Elsa demo",
                   "published": now.isoformat()} for t, s in news],
    }, indent=1), encoding="utf-8")  # fmt: skip
    (folder / MARKER).write_text(f"Elsa demo data, written {datetime.now():%Y-%m-%d %H:%M}\n")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("folder", type=Path, help="where to write the demo (a new folder)")
    parser.add_argument("--remove", action="store_true", help="delete a demo folder")
    parser.add_argument("--currency", default="SEK", help="three capital letters, e.g. EUR")
    args = parser.parse_args()
    folder = args.folder.expanduser()
    if args.remove:
        if not (folder / MARKER).exists():
            print(f"{folder} is not a demo folder (no {MARKER}); nothing removed.")
            return 1
        shutil.rmtree(folder)
        print(f"Removed the demo folder {folder}.")
        return 0
    if folder.exists() and any(folder.iterdir()) and not (folder / MARKER).exists():
        print(f"{folder} already has data in it. Pick a new folder for the demo.")
        return 1
    folder.mkdir(parents=True, exist_ok=True)
    write(folder, date.today(), args.currency)
    print(f"Demo data written to {folder}. Run Elsa with APP_DATA_DIR={folder}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
