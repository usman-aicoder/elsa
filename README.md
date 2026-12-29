# Elsa

**A small personal assistant for daily life that runs at home on a Raspberry Pi.**

You talk to Elsa in your own words, in Telegram or in its web app. She keeps your calendar,
reminders, expenses, food plan, shopping list and your family's health in plain files on your
own machine. A small AI model on the Pi works out what you mean, and Elsa's code does the
actual work. Anything that saves or changes data asks **Yes / Cancel** first.

![Elsa's home screen](docs/images/home.png)

<p align="center">
  <img src="docs/images/health.png" width="49%" alt="A family member's health report card">
  <img src="docs/images/food.png" width="49%" alt="The week's food plan">
</p>

> The screenshots use the made-up demo family that ships with Elsa (see
> [Try the demo](#try-the-demo-5-minutes)). No real person's data is in this repository.

---

## Why Elsa

- **Yours, at home.** Your data lives in Markdown files on your own Pi or computer, which you
  can read, edit and back up. There is no cloud account and no subscription.
- **Talk normally.** Write "dentist tomorrow at 9", "spent 240 on groceries" or "dinner
  tomorrow: biryani" in Telegram or the web app, or say it into the microphone.
- **The AI suggests, the code decides.** A model proposes which action you meant. Elsa's code
  checks every value (dates, amounts, which item you mean) and shows you a card. Nothing is
  saved until you press Yes.
- **Works offline.** The local models (Qwen through Ollama, and Cactus Needle) run on the Pi.
  A stronger cloud model is optional, has its own switch for each kind of use, and uses your
  own API key.
- **The whole family.** Each Telegram chat can be one family member. They see their own health
  data, and the web app shows everyone.

## Features

### Talking to Elsa
- **Telegram bot.** Write, send a voice message, or send a photo of a receipt or your food.
  You can run more than one bot, and each chat can be a different family member.
- **Web app** with an Ask box, a chat bubble on every page and a microphone. Speech is turned
  into text on the device with Cactus Whistle, and the audio is never stored.
- **Yes / Cancel cards** for everything that saves. You can change or delete things from chat
  too ("move the dentist to 10:30", "change the last expense to 300").
- **A built-in guide.** Say "hi Elsa" to see what Elsa can do, or name a topic ("expenses") to
  see how to use it, with buttons to try it.
- **Model first (optional).** With the cloud-model switch on, a stronger model reads every
  sentence and Elsa's code still checks and decides. With no internet, Elsa's own rules and
  the local model answer, and the reply says so.

### Calendar and reminders
- Events and plans, kept in step with **Google Calendar** if you connect it.
- Reminders, once or repeating ("every Monday at 8"). In Telegram they arrive with **Done**
  and **Snooze** buttons.
- "What's on this week?", "Events in January" or "Reminders next week" are worked out in code,
  for any period.

### Money
- Expenses by category, a monthly budget, and a summary by category.
- **Receipts**: send a photo or PDF. Elsa reads the items with Tesseract (Swedish and English),
  or with the cloud model if you switch that on. You can save a receipt as one expense, split
  it by category, or attach it to an expense you already logged.
- Questions about what you bought: "How many milk did we buy this month?"

### Food and groceries
- **A week's food plan** of breakfast, lunch and dinner, made from the dishes you eat, with
  calories, ingredients and steps. The cloud model can write a healthy week if you allow it.
- **A shopping list** you edit by chat ("add milk and eggs"). Elsa suggests what to buy from
  your receipts and next week's plan, and learns "never suggest cola" or "always milk weekly".
- **Cheaper offers**: a web search for your list in the shops near you.

### Health, for each family member
- Calories, weight, blood sugar, steps, activity and water, with **goals**.
- A **report card** for each person, a **night report card**, a morning check-in, and gentle
  reminders: meals, water every hour, a short break, a walk.
- **Calories from words or a photo**: "Dinner: chicken soup and two breads", or a picture of
  your plate. You get an estimate to correct before you log it.
- A **health setup** chat in Telegram that asks a few questions and saves nothing until you
  press the last Save.

### Everything else
- **Notes**: quick things without a time (sizes, passwords on the fridge, ideas).
- **Circles**: family, friends and colleagues, with **birthdays** and important dates on the
  home screen.
- **The morning briefing**: today's plans, reminders, money and weather, written by the local
  model and checked by code.
- **News and weather**: your own RSS feeds, a news ticker and the local forecast.
- **Email (Gmail)**: what's unread, read one email, and save drafts. Elsa never sends email.
- **Travel**: public-transport routes with live times (currently Stockholm's SL), from your
  home or your shared location, with a reminder to leave.
- **Web search** for public facts (Perplexity, with your own key).
- **The look**: painted wallpaper scenes that change with the time of day, or your own photo,
  dark mode, a phone layout, and a **tablet home display** for the kitchen.
- **Backups**: a backup every night, an optional copy to a USB drive, and restore.
- **Teaching Elsa**: questions and answers are kept on your machine with your 👍 / 👎, ready
  for training a local model later. Email content is never kept.

## How it works

```mermaid
flowchart LR
    You["You: Telegram, web app, voice"] --> Rules{"Elsa's code:<br/>guide, setup, buttons"}
    Rules -->|"anything else"| Model["A model proposes an action<br/>(Needle on the Pi, or your cloud model)"]
    Model --> Check["Elsa's code checks it:<br/>dates, amounts, which item"]
    Check -->|"reads"| Answer["Answer"]
    Check -->|"saves or changes"| Card["Yes / Cancel card"]
    Card -->|"Yes"| Files[("Markdown files<br/>on your machine")]
```

| Part | What it is |
|---|---|
| Backend | Python 3.11+, FastAPI, APScheduler |
| Web app | React, Vite, TypeScript, Tailwind CSS, TanStack Query |
| Local models | [Ollama](https://ollama.com) with Qwen 2.5 (0.5B) for answers and the briefing; [Cactus Needle](https://pypi.org/project/cactus-needle/) to pick an action, and Whistle for speech |
| Optional cloud model | Anthropic (Claude) or OpenAI (GPT), with your own key and a switch for each use |
| Data | Plain Markdown files (`calendar.md`, `expenses.md`, `health.md`, …) in one folder |

## Try the demo (5 minutes)

The demo is a made-up family (Alex, Sara and Mia) with a few weeks of life, dated around the
day you create it. It goes in its own folder, separate from your real data. You need
**Python 3.11+** and **Node.js 20+**.

```bash
git clone https://github.com/usman-aicoder/elsa.git
cd elsa

# 1. Build the web app (the backend serves it)
cd frontend && npm ci && npm run build && cd ..
cp -r frontend/dist frontend-dist          # Windows PowerShell: Copy-Item -Recurse frontend/dist frontend-dist

# 2. Install the backend
cd backend
python -m venv .venv
source .venv/bin/activate                  # Windows: .venv\Scripts\activate
pip install -r requirements.txt

# 3. Make the demo data and start Elsa on it
python scripts/demo_data.py ~/elsa-demo
APP_DATA_DIR=~/elsa-demo NEEDLE_ENABLED=0 SPEECH_ENABLED=0 uvicorn app.main:app --port 8000
```

On Windows PowerShell, set the variables first and then start Elsa:
`$env:APP_DATA_DIR="$HOME\elsa-demo"; $env:NEEDLE_ENABLED="0"; $env:SPEECH_ENABLED="0"; uvicorn app.main:app --port 8000`.

Open **http://localhost:8000**. Without the local models, the pages, buttons and the guide all
work. To get chat that understands you, install Ollama and Needle (see
[docs/INSTALL.md](docs/INSTALL.md)) or add a cloud-model key in **Settings → Frontier model**.

### Removing the demo data

The demo never touches your own data. Your real Elsa uses `~/elsa-data`, which starts empty
and greets you with a short setup. To delete the demo:

```bash
python scripts/demo_data.py ~/elsa-demo --remove    # only removes a folder the script made
```

If you started using the demo folder for real and want to keep it but empty it,
`python -m app.jobs.reset_data --yes` makes a backup first and then empties the calendar,
reminders, expenses and notes.

## Install for real

Elsa is built and used daily on a **Raspberry Pi 5**, and also runs on an ordinary Linux,
macOS or Windows computer. [docs/INSTALL.md](docs/INSTALL.md) covers:

1. Python, Ollama with Qwen, and (on the Pi) Cactus Needle and Whistle.
2. `backend/.env`: your timezone, city, currency and week start.
3. Running Elsa as a service that starts with the Pi.
4. Connecting the optional parts in **Settings**:
   - **Telegram**: make a bot with @BotFather, then paste its token.
   - **Google Calendar and Gmail**: use your own Google Cloud OAuth client (Desktop app).
   - **Frontier model**: an Anthropic or OpenAI key, with separate switches for sentences,
     answers, receipts, food photos and the food plan.
   - **Web search**: a Perplexity key.
   - **Routes**: your home address.

Every key is stored on your machine in `secrets.json` (readable only by you) and never logged.

## Privacy and safety

- Your data stays in one folder on your machine. Nothing leaves it unless you switch on
  something that needs the internet (weather, news, Google, Telegram, the cloud model, web
  search). Each of those says what it sends.
- **Elsa has no login.** It is made for your home network. **Never open port 8000 to the
  internet.** To reach Elsa when you are away, use Telegram, or a private network such as
  Tailscale or WireGuard. See [SECURITY.md](SECURITY.md).

## Project layout

```
backend/        FastAPI app (app/), tests (tests/), scripts (demo data, checks, training export)
frontend/       The web app (React + Vite)
data-sample/    Small fixed data used by the tests
deploy/         The systemd service, Ollama settings, a script to copy the web app to the Pi
docs/           Install guide, screenshots, and the design notes behind each feature
```

## Development

```bash
cd backend && pip install -r requirements-dev.txt && pytest -q      # about 930 tests
cd frontend && npm run dev        # http://localhost:5173, talks to the backend on :8000
npx vitest run && npx tsc -b && npx eslint src
```

The design notes in [docs/design](docs/design) explain why things work the way they do
(voice, circles, food, and how the AI is used).

## Roadmap

- One-command install (Docker Compose, and an install script for the Pi)
- Public-transport routes and receipt languages beyond Stockholm and Swedish
- More chat apps (WhatsApp, Signal)
- A local model fine-tuned (LoRA) on your own 👍 / 👎 examples, so the Pi understands you
  better without the cloud

Ideas and bug reports are welcome in [Issues](https://github.com/usman-aicoder/elsa/issues).
See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE)
