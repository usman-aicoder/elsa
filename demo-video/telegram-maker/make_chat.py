"""Runs Elsa (its real code) on the demo family with a fake Telegram through one day of chat,
and writes each screenshot's chat (messages, buttons, times) to <out_dir>/scenes.json.

    cd backend
    python ../demo-video/telegram-maker/make_chat.py ../demo-video/telegram-maker/out

Everything Elsa sends is its own text and buttons. Two things are stand-ins: Telegram itself
(the fake from tests/test_telegram.py), and Needle's choice of action for the typed sentences
(SCRIPT below, as in the tests). Ollama is off, so no model writes any of the text. The weather
is a made-up grey winter day. The demo data goes in <out_dir>/data, never in your own data.
"""

import importlib.util
import json
import shutil

import httpx
import sys
import time as clock_time
from datetime import date, datetime, time, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path.cwd()))

from app.ai.needle_router import NeedleRouter  # noqa: E402
from tests.conftest import make_client  # noqa: E402
from tests.test_telegram import TOKEN, FakeTelegram, call  # noqa: E402

OUT = Path(sys.argv[1])
TZ = ZoneInfo("Europe/Stockholm")
DAY = date.today()
NOW = [datetime.combine(DAY, time(6, 55), TZ)]
CHAT = 4242


def clock():
    return NOW[0]


def at(hh, mm):
    NOW[0] = datetime.combine(DAY, time(hh, mm), TZ)


# --- the demo family, plus Alex's reminder times and yesterday's meals -------------------------
spec = importlib.util.spec_from_file_location("demo", "scripts/demo_data.py")
demo = importlib.util.module_from_spec(spec)
spec.loader.exec_module(demo)
data = OUT / "data"
if data.exists():
    shutil.rmtree(data)
data.mkdir(parents=True)
demo.write(data, DAY)
y = (DAY - timedelta(days=1)).isoformat()
health = (data / "health.md").read_text("utf-8")
health = health.replace(
    "## About\n",
    f"- h-f001 | {y} 07:35 | Alex | calories | 560 | breakfast: Paratha with omelette\n"
    f"- h-f002 | {y} 18:40 | Alex | calories | 650 | dinner: Chicken biryani\n"
    f"- h-f003 | {y} 20:00 | Alex | water | 6 |\n"
    "## About\n"
    "- Alex | remind | breakfast 07:30, lunch 12:30, dinner 18:30, walk 17:30, report 21:30, "
    "water every 2h, breaks every 2h\n"
    "- Alex | plan | yes\n",
)
today_later = [f"| {DAY.isoformat()} {t} |" for t in ("13:00", "18:00", "20:00", "21:00")]
health = "\n".join(
    line for line in health.split("\n")
    if not any(t in line for t in today_later)
    and not (f"| {y} 20:00 | Alex | water |" in line)  # yesterday's water is h-f003 above
)  # the day is lived through below, so nothing later than the morning is logged yet
(data / "health.md").write_text(health, "utf-8")


# --- Telegram: record what Elsa sends, with the time ------------------------------------------
class World(FakeTelegram):
    def __init__(self):
        super().__init__()
        self.ollama = "down"  # no made-up model text: the coach and the briefing use code words
        self.log: list[dict] = []

    def __call__(self, request):
        url = str(request.url)
        if "open-meteo" in url:  # a grey winter day in Stockholm, light snow in the morning
            days = [(DAY + timedelta(days=i)).isoformat() for i in range(7)]
            hours = [f"{d}T{h:02d}:00" for d in days[:2] for h in range(24)]
            codes = ([3] * 6 + [71] * 5 + [3] * 13) * 2
            return httpx.Response(200, json={
                "current": {"temperature_2m": -2.4, "weather_code": 71, "wind_speed_10m": 9.0},
                "daily": {"time": days, "temperature_2m_max": [1, 2, 0, -1, 1, 3, 2],
                          "temperature_2m_min": [-4, -3, -5, -6, -4, -2, -3],
                          "weather_code": [71, 3, 3, 0, 3, 61, 3],
                          "precipitation_probability_max": [60, 20, 10, 0, 15, 70, 30]},
                "hourly": {"time": hours, "temperature_2m": [-3 + (h % 24) / 8 for h in
                                                              range(48)],
                           "weather_code": codes,
                           "precipitation_probability": [60 if c == 71 else 10 for c in codes]},
            })  # fmt: skip
        if "api.telegram.org" in url and "/file/bot" not in url:
            method = url.split("/bot")[1].split("/")[1]
            p = json.loads(request.content or b"{}")
            if method == "sendMessage":
                rows = (p.get("reply_markup") or {}).get("inline_keyboard", [])
                self.log.append({"who": "elsa", "text": p["text"], "at": f"{clock():%H:%M}",
                                 "buttons": [[(b["text"], b["callback_data"]) for b in r]
                                             for r in rows]})  # fmt: skip
            elif method == "editMessageReplyMarkup":
                self.log[int(p["message_id"])]["buttons"] = []
        return super().__call__(request)


SCRIPT = {
    "coffee with omar tomorrow at 3 pm": call(
        "add_event", {"title": "Coffee with Omar", "when": "tomorrow at 3 pm"}
    ),
    "i spent 240 on groceries at ica": call(
        "log_expense", {"amount": 240, "category": "groceries", "note": "ICA"}
    ),
    "how much did i spend this month?": call("expense_summary", {"period": "month"}),
    "what's on this week?": call("list_events", {"range": "this week"}, 0.8),
    "what's on tomorrow?": call("list_events", {"range": "tomorrow"}, 0.8),
    "remind me at 18:00 to call the plumber": call(
        "add_reminder", {"text": "call the plumber", "when": "at 18:00"}
    ),
}
seen: list[str] = []


class Agent:
    def complete(self, text):
        seen.append(text)
        return SCRIPT.get(text.strip().lower(), {"type": "text", "function_calls": [],
                                                 "confidence": 0.05})  # fmt: skip


world = World()
needle = NeedleRouter(loader=lambda: Agent())
scenes: dict[str, list] = {}

with make_client(world, needle=needle, data_dir=data, clock=clock) as api:
    needle.load()
    state = api.app.state
    hub = state.telegram

    def deliver(update):
        api.portal.call(hub.bot("b1").handle_update, update)

    def say(text):
        world.log.append({"who": "me", "text": text, "at": f"{clock():%H:%M}", "buttons": []})
        deliver({"update_id": 1, "message": {"chat": {"id": CHAT, "type": "private"},
                 "from": {"first_name": "Alex"}, "text": text,
                 "date": int(clock_time.time())}})  # fmt: skip

    def tap(label, index=None):
        """Taps a button on the newest message that has it."""
        found = [i for i, m in enumerate(world.log)
                 if any(t == label for row in m["buttons"] for t, _ in row)]  # fmt: skip
        if not found:
            print(f"!! no button {label!r} at {clock():%H:%M}")
            return
        idx = index if index is not None else max(found)
        data_ = next(d for row in world.log[idx]["buttons"] for t, d in row if t == label)
        deliver({"update_id": 2, "callback_query": {"id": "cb1", "data": data_, "message": {
            "message_id": idx, "chat": {"id": CHAT, "type": "private"}}}})  # fmt: skip

    def tap_prefix(start):
        labels = [t for m in world.log for row in m["buttons"] for t, _ in row
                  if t.startswith(start)]  # fmt: skip
        if labels:
            tap(labels[-1])
        else:
            print(f"!! no button starting {start!r} at {clock():%H:%M}")

    def tap_tip():
        """The break's done button on the newest hourly message (its second row)."""
        m = next((m for m in reversed(world.log) if any(
            d.startswith("hn:did:") for row in m["buttons"] for _, d in row)), None)
        if m:
            tap(next(t for row in m["buttons"] for t, d in row if d.startswith("hn:did:")))

    def tick(hh, mm):
        at(hh, mm)
        api.portal.call(hub.tick)

    def shot(name):
        scenes[name] = json.loads(json.dumps(world.log))

    # connect the demo bot to Alex
    assert api.post("/api/settings/telegram/bots", json={"token": TOKEN}).status_code == 201
    api.post("/api/settings/telegram/bots/b1/pair")
    code = api.get("/api/settings/telegram").json()["bots"][0]["pairing_code"]
    say(f"/pair {code}")
    hub.bot("b1").set_options(str(CHAT), True, True, False, "Alex")
    world.log.clear()

    # the morning
    at(7, 0)
    api.portal.call(state.weather.refresh, clock())
    api.portal.call(state.briefing.build)
    tick(7, 0)
    shot("A_morning_checkin")
    at(7, 5)
    tap("😀 Going well")
    tick(7, 30)
    shot("B_breakfast_plan")
    at(7, 41)
    tap(next(t for row in world.log[-1]["buttons"] for t, _ in row if t.startswith("✓ Ate")))
    tick(8, 0)
    shot("C_breakfast_logged")

    # the guide
    at(8, 40)
    say("hi Elsa")
    shot("D_guide")

    # a card: Yes saves it
    at(9, 12)
    say("Coffee with Omar tomorrow at 3 pm")
    shot("E_card")
    at(9, 12)
    tap("✓ Yes")
    shot("F_card_saved")

    # water and a break
    tick(11, 0)
    shot("G_water_break")
    at(11, 3)
    tap("+2 glasses")
    shot("H_water_logged")

    # money
    at(12, 10)
    say("I spent 240 on groceries at ICA")
    tap("✓ Yes")
    shot("I_expense_saved")
    at(12, 11)
    say("how much did I spend this month?")
    shot("J_money_month")

    # lunch from the plan, water and a break
    tick(13, 0)  # lunch: Elsa learned 13:00 from the demo's lunches; water and a break too
    at(13, 4)
    tap_prefix("✓ Ate")
    tap("+1 glass")

    # tomorrow
    at(13, 20)
    say("what's on tomorrow?")
    shot("K_tomorrow")
    tick(15, 0)
    at(15, 10)
    tap("+2 glasses")

    # shopping list
    at(16, 5)
    say("add milk, eggs and bananas to the shopping list")
    shot("L_shopping_card")
    if any(t == "✓ Yes" for row in world.log[-1]["buttons"] for t, _ in row):
        tap("✓ Yes")
    at(16, 6)
    say("what's on the shopping list?")
    shot("M_shopping_list")

    # water, the walk and the reminder
    tick(17, 0)
    at(17, 2)
    tap("+1 glass")
    tick(17, 30)
    at(17, 58)
    tap("✓ 30 min")
    tick(18, 0)
    shot("N_reminder")

    # dinner from the plan, the last water, and the report card
    tick(18, 30)
    at(19, 15)
    tap(next((t for row in world.log[-1]["buttons"] for t, _ in row if t.startswith("✓ Ate")),
             "none"))  # fmt: skip
    tick(19, 15)
    at(19, 20)
    tap("+2 glasses")
    tick(21, 0)
    at(21, 2)
    tap_tip()
    tick(21, 30)
    shot("O_report_card")

(OUT / "scenes.json").write_text(json.dumps(scenes, ensure_ascii=False, indent=1), "utf-8")
print("model saw:", seen)
for name, msgs in scenes.items():
    print(f"\n=== {name} ({len(msgs)} messages)")
    for m in msgs[-3:]:
        print(f"[{m['who']} {m['at']}] {m['text']}")
        for row in m["buttons"]:
            print("   ", " | ".join(t for t, _ in row))
