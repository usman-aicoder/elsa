# Installing Elsa

Elsa is a Python backend that also serves the built web app on port 8000. It reads and writes
Markdown files in one data folder (`~/elsa-data` by default). The steps below are for a
**Raspberry Pi 5 with Raspberry Pi OS (64-bit)**, which is where Elsa is built and used every
day. On another Linux or macOS machine the steps are the same, and the "Pi only" parts are
optional.

To look around first, use the demo in the [README](../README.md#try-the-demo-5-minutes).

## 1. Get the code and the Python environment

```bash
cd ~
git clone https://github.com/usman-aicoder/elsa.git
python3 --version                          # 3.11 or newer
python3 -m venv ~/elsa-env
source ~/elsa-env/bin/activate
pip install --upgrade pip
pip install -r ~/elsa/backend/requirements.txt
```

## 2. The local models

**Ollama with Qwen** writes chat answers and the morning briefing.

```bash
curl -fsSL https://ollama.com/install.sh | sh
ollama pull qwen2.5:0.5b
# On the Pi: settings that keep the model small and loaded
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo cp ~/elsa/deploy/ollama-override.conf /etc/systemd/system/ollama.service.d/override.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
```

**Cactus Needle** picks the action when you write to Elsa, and **Whistle** (part of the same
package) turns speech into text. Both are used on the Pi (ARM64):

```bash
source ~/elsa-env/bin/activate
pip install cactus-needle
cd ~/elsa/backend
HF_HUB_OFFLINE=0 python scripts/check_needle.py               # first run downloads the model
HF_HUB_OFFLINE=0 python scripts/check_whistle.py --download    # the speech weights, once
```

If you can't install Needle, set `NEEDLE_ENABLED=0` and `SPEECH_ENABLED=0` in `backend/.env`.
Elsa then uses its own rules, plus the cloud model if you add a key (step 6).

## 3. Settings in `backend/.env`

```bash
cp ~/elsa/backend/.env.example ~/elsa/backend/.env
nano ~/elsa/backend/.env
```

| Setting | What it is | Example |
|---|---|---|
| `APP_DATA_DIR` | Where your data lives | `/home/pi/elsa-data` |
| `TZ` | Your timezone | `Europe/London` |
| `LOCATION_NAME`, `LOCATION_LAT`, `LOCATION_LON` | For the weather | `London`, `51.51`, `-0.13` |
| `CURRENCY` | Three capital letters | `GBP` |
| `WEEK_START` | `mon` or `sun` | `mon` |
| `LLM_MODEL` | The Ollama model | `qwen2.5:0.5b` |

Also set the Pi's clock to your timezone: `sudo timedatectl set-timezone Europe/London`.

## 4. The web app

The Pi doesn't need Node.js. Build the web app on your computer and copy it over:

```bash
# on your computer, in the repo
bash deploy/push_frontend.sh pi@<pi-address>
```

Or build it on the Pi itself, if Node.js 20+ is installed there:
`cd ~/elsa/frontend && npm ci && npm run build && cp -r dist ../frontend-dist`.

## 5. Run Elsa as a service

```bash
sudo cp ~/elsa/deploy/elsa.service /etc/systemd/system/
sudo systemctl daemon-reload && sudo systemctl enable --now elsa
journalctl -u elsa -f                       # the log
curl -s localhost:8000/api/health           # {"ok":true}
```

Open `http://<pi-address>:8000` on any phone or computer at home. The first visit asks a few
questions (family, monthly budget, important dates). Each one can be skipped and changed later.

To update later: `cd ~/elsa && git pull`, run `pip install -r backend/requirements.txt` if the
requirements changed, copy the web app again, and run `sudo systemctl restart elsa`.

## 6. Connect what you want (Settings page)

Each part is optional and can be turned off again.

- **Telegram.** In Telegram, open @BotFather, send `/newbot` and paste the token into
  **Settings → Telegram**. Then send the bot the one-time pairing code Settings shows. The bot
  ignores every chat that isn't paired. Choose who each chat is for, which keeps each person's
  health private. You can add more bots.
- **Google Calendar and Gmail.** In your own Google Cloud project, make an OAuth client of
  type **Desktop app**. Add yourself as a test user and publish the consent screen, or Google
  ends the sign-in after 7 days. **Settings → Google** shows these steps. Paste the client ID
  and secret there, press Connect, then paste back the address Google ends on. Gmail drafts
  need a separate "Allow Gmail drafts". Elsa never sends email.
- **Frontier model.** An Anthropic or OpenAI key, with a switch for each use: sentences,
  answers, receipts, food photos and the food plan. Nothing is sent to it with a switch off.
- **Web search and cheaper offers.** A Perplexity key.
- **Routes.** Your home address. Routes use SL (Stockholm) for now.
- **Backups.** A backup is made every night in `~/elsa-backups`. Settings can also copy it to
  a USB drive and restore it.

Keys are kept in `<data>/secrets.json` with permission 600 and are never written to the logs.

## Optional extras

**Reading receipts from photos** needs Tesseract:

```bash
sudo apt install tesseract-ocr tesseract-ocr-eng tesseract-ocr-swe
sudo systemctl restart elsa
```

**The microphone in the web app.** Browsers only allow the microphone on `https://` or
`localhost`. For `http://<pi-address>:8000`, open `chrome://flags/#unsafely-treat-insecure-origin-as-secure`
(Edge: `edge://flags/…`), add the address, enable it and restart the browser. Voice messages
in Telegram work without this.

**A tablet as a home display.** Open `http://<pi-address>:8000/display` on the tablet and turn
on **Settings → Tablet display → Use this device as a home display**.

## Starting fresh

```bash
sudo systemctl stop elsa
cd ~/elsa/backend && source ~/elsa-env/bin/activate
python -m app.jobs.reset_data          # shows what it would do
python -m app.jobs.reset_data --yes    # backup first, then empties calendar, reminders, expenses, notes
sudo systemctl start elsa
```

## Never open Elsa to the internet

Elsa has no login, so anyone who can reach port 8000 can read and change your data. Keep it
on your home network. Use Telegram, or a private network such as Tailscale or WireGuard, when
you are away. See [SECURITY.md](../SECURITY.md).
