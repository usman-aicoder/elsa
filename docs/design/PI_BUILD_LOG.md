# Building Elsa on a Pi: the phase log

> These are the notes from building Elsa phase by phase on a Raspberry Pi 5, kept for the
> details (RAM checks, offline tests, the voice set-up). **To install Elsa, use
> [docs/INSTALL.md](../INSTALL.md).** Branch names and test counts below are from that time.

## Phase 1

Run these on the Pi over SSH (user `pi`). Each step says how to check it worked.

## 1. Code

```bash
cd ~
git clone https://github.com/alex-aicoder/elsa.git
cd ~/elsa
```

## 2. Python environment

```bash
python3 --version                        # expect 3.11.x
python3 -m venv ~/elsa-env
source ~/elsa-env/bin/activate
pip install --upgrade pip
pip install -r ~/elsa/backend/requirements-dev.txt
```

## 3. Needle check (first task of Phase 1)

```bash
source ~/elsa-env/bin/activate
pip install cactus-needle
cd ~/elsa/backend
python scripts/check_needle.py
```

Expected: it loads, the expense sentence picks `log_expense` with amount 240 and category groceries, and the France question returns no function call.

- The **first** run may download the model, so the Pi needs internet for it.
- After that, test offline: `HF_HUB_OFFLINE=1 python scripts/check_needle.py`.
- Record `pip show cactus-needle` (version) and the RAM figures in the Phase 1 notes, then pin the version in `requirements.txt`.

## 4. Ollama

```bash
ollama --version
ollama list                               # qwen2.5:0.5b should be listed
ollama pull qwen2.5:0.5b                  # only if missing
sudo mkdir -p /etc/systemd/system/ollama.service.d
sudo cp ~/elsa/deploy/ollama-override.conf /etc/systemd/system/ollama.service.d/override.conf
sudo systemctl daemon-reload && sudo systemctl restart ollama
systemctl show ollama --property=Environment   # shows the three OLLAMA_ settings
curl -s http://127.0.0.1:11434/api/tags          # JSON with the model list
```

## 5. Backend config and data folder

```bash
cp ~/elsa/backend/.env.example ~/elsa/backend/.env
mkdir -p ~/elsa-data/cache ~/elsa-backups
sudo timedatectl set-timezone Europe/Stockholm
```

## 6. Tests and first run

```bash
source ~/elsa-env/bin/activate
cd ~/elsa/backend
pytest -q                                 # all tests pass
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

From the laptop: `curl http://<pi-ip>:8000/api/status`.

## 7. Phase 1 gate on the Pi

- [ ] `pytest -q` passes on the Pi.
- [ ] Status shows Needle `loaded` and the model `available`.
- [ ] `sudo systemctl stop ollama` → status still answers, model `ollama_reachable: false`. Start it again.
- [ ] Idle RAM recorded: `free -h` with the backend running and Needle loaded.
- [ ] Wi-Fi/internet off (or router WAN unplugged) → restart Uvicorn → it starts and Needle loads.
- [ ] Laptop dashboard shows Online, RAM, temperature, Needle loaded, model available.
- [ ] Stop Uvicorn (Ctrl+C) → the tile shows Offline within 10 s.

---

# Updating the Pi (every phase from now on)

```bash
cd ~/elsa
git fetch
git checkout <branch>          # e.g. phase-2-dashboard; or stay on main after the PR is merged
git pull
source ~/elsa-env/bin/activate
pip install -r backend/requirements-dev.txt   # only needed when requirements change
cd backend && pytest -q
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

# Phase 2 — sample data and weather

Phase 2 shows data from Markdown files in `~/elsa-data/`. Start with the sample files
(dated around 26 Oct – 1 Nov 2026); your real data replaces them in Phase 3.

```bash
cp ~/elsa/data-sample/*.md ~/elsa-data/
ls ~/elsa-data                # calendar.md expenses.md notes.md preferences.md reminders.md
```

Weather is fetched from Open-Meteo at startup and every 30 minutes into
`~/elsa-data/cache/weather.json`. Check it with:

```bash
curl -s localhost:8000/api/weather | python3 -m json.tool | head -20
```

## Phase 2 gate on the Pi

- [ ] `pytest -q` passes on the Pi.
- [ ] Dashboard on the laptop shows Today (time, date, weather), Reminders, This week, Upcoming, Money, System.
- [ ] Data on screen matches the sample files by eye.
- [ ] Phone at 375 px wide: tiles stack in one column and nothing is cut off.
- [ ] Internet off → restart → dashboard still loads; weather shows "Last updated …" once older than 2 hours.
- [ ] Add a broken line to `~/elsa-data/calendar.md` (e.g. date `2026-02-30`) → a yellow warning appears, other events still show. Remove it again.
- [ ] Record `/api/dashboard` response time on the Pi: `curl -s -o /dev/null -w "%{time_total}\n" localhost:8000/api/dashboard`

# Phase 3 — your real data, backups and restore

## Switch from sample data to your own

The sample files were only for Phase 2. Start Phase 3 with empty files (or keep any lines
you want) — from now on everything is added through the dashboard.

```bash
mkdir -p ~/elsa-data/old-sample && mv ~/elsa-data/*.md ~/elsa-data/old-sample/
cp ~/elsa/data-sample/preferences.md ~/elsa-data/    # categories, dinner ideas, feeds
nano ~/elsa-data/preferences.md                          # adjust if you like
```

The other files (`calendar.md`, `reminders.md`, `expenses.md`, `notes.md`) are created
automatically on the first save. `preferences.md` is the one file you edit by hand; the
backend picks up changes without a restart.

## Backups

A backup of all `.md` files runs every night at 03:15 into `~/elsa-backups/`
(the newest 14 are kept). Make one by hand and list them:

```bash
cd ~/elsa/backend && source ~/elsa-env/bin/activate
python -m app.jobs.backup           # makes a backup now
python -m app.jobs.backup --list    # shows backups and their files
```

## Restoring a backup

1. Stop the backend (Ctrl+C in the Uvicorn window).
2. Copy the chosen backup over the data folder:
   ```bash
   ls ~/elsa-backups/                                   # pick one, e.g. 2026-11-02_031500
   cp ~/elsa-backups/2026-11-02_031500/*.md ~/elsa-data/
   ```
3. Start the backend again. The dashboard shows the restored data.

## Backups off the Pi (Settings → Backups)

The nightly backups are on the same SD card as the data, so keep a copy somewhere else too.
In **Settings → Backups**:

- **Download a backup**: a zip of the `.md` files and `appearance.json` goes to the computer
  or phone you are using. Save it on a USB stick or another drive.
- **USB drive on the Pi**: plug a USB stick into the Pi and press **Back up to <name>**. The
  copy goes into `elsa-backups/` on the stick (the newest 30 are kept). Wait for "You can
  remove the drive" before pulling it out.
- **Restore** works from a downloaded zip, from the stick, or from a nightly backup on the Pi.
  It asks first, and makes a backup of the data as it is before it writes anything, so a
  wrong restore can be undone. No restart is needed.

The Perplexity key (`secrets.json`) is never in a downloaded zip or on the stick, and a
restore never changes it: enter the key again on a new Pi.

The Pi looks for drives in `/media` and `/mnt`. Raspberry Pi OS with the desktop mounts a
stick at `/media/pi/<name>` by itself. On Raspberry Pi OS Lite, mount it by hand:

```bash
lsblk                                  # find the stick, e.g. sda1
sudo mkdir -p /mnt/usb
sudo mount -o uid=$(id -u),gid=$(id -g) /dev/sda1 /mnt/usb
# ... back up in Settings, then:
sudo umount /mnt/usb
```

## Phase 3 gate on the Pi

- [ ] `pytest -q` passes on the Pi.
- [ ] Add, edit and delete an event, a reminder, an expense and a note from the laptop.
- [ ] Tick a reminder on the dashboard; untick it again.
- [ ] Try bad input (empty title, amount `-5`, end time before start) → a clear message, nothing saved.
- [ ] Phone: log an expense and tick a reminder at `http://192.168.1.50:5173`.
- [ ] Backup by hand → `--list` shows it → restore test: delete a note, restore the backup, the note is back.
- [ ] Next morning: a backup from 03:15 is in `--list`.
- [ ] **One week of real use with no hand edits** (except `preferences.md`). Write down anything awkward.

# Phase 4 — chat commands with Needle

```bash
cd ~/elsa && git fetch && git checkout phase-4-needle && git pull
source ~/elsa-env/bin/activate
pip install -r backend/requirements-dev.txt     # adds PyYAML for the harness
cd backend && pytest -q
```

## The harness (the baseline for fine-tuning)

Stop Uvicorn first (Ctrl+C): the harness loads its own copy of Needle.

```bash
cd ~/elsa/backend
python scripts/run_harness.py --save
```

It runs the 37 sentences in `tests/command_set.yaml` and prints one line each
(`PASS` / `ASK` / `FAIL`, confidence, latency), then the totals. `--save` writes the full
result to `~/elsa-data/logs/harness-<date>.json`. **Send me the printed output** — it is the
Phase 4 baseline that fine-tuning in Phase 6 is measured against.

- `PASS`: right tool and details, handled without extra questions.
- `ASK`: right tool, but a detail is off or Elsa asks first — the card catches it.
- `FAIL`: wrong tool or refused when it should act. A `!` marks a **critical** failure: it
  proposed an action for a sentence that must be refused (e.g. "delete …").

Then start Uvicorn again and try the chat box at the top of the dashboard.

## Testing sentences yourself (traces)

With Uvicorn running, from `~/elsa/backend`:

```bash
python scripts/ask.py "how much this month?"                 # one or more sentences
python scripts/ask.py                                       # interactive, empty line stops
tail -n 5 ~/elsa-data/logs/commands.jsonl                 # the same traces, as JSON
```

Each sentence prints the guard, Needle's raw answer (with its own tool names), confidence,
the rules, any words put back, and the decision. Nothing is saved: writes stay unconfirmed
cards. In the browser, open **How Elsa decided** under any answer for the same trace.

## Phase 4 gate

- [ ] `pytest -q` passes on the Pi.
- [ ] Harness run saved; PASS / ASK / FAIL and latency recorded in PROJECT.md.
- [ ] Every write from chat shows a card first; Save writes it, Cancel writes nothing.
- [ ] "Delete …" / "Change …" from chat never changes anything.
- [ ] 20 real commands from the phone; note anything confusing.
- [ ] Command log: `curl -s localhost:8000/api/command/log?limit=5 | python3 -m json.tool`

## Phase 5: Qwen, briefing, news, web search

No new Python packages. Update and test:

```bash
cd ~/elsa && git fetch && git checkout phase-5-intelligence && git pull
source ~/elsa-env/bin/activate
cd backend && pytest -q                      # expect 252 passed
ollama list                                  # qwen2.5:0.5b must be listed
```

The 10-question gate on the real Qwen (uses a copy of data-sample/, not your data):

```bash
python scripts/run_chat_eval.py              # PASS/FAIL per answer, first-token time, lowest free RAM
python scripts/run_harness.py --save         # Needle with 9 tools; compare with run 2 (25 / 8 / 4)
```

Then start Uvicorn. One minute after start the briefing for today is built if it is missing;
after that it is built every day at 05:30 (`BRIEFING_HOUR` / `BRIEFING_MINUTE` in `.env`).
News is fetched every hour. Generated files: `~/elsa-data/cache/briefing-*.json`,
`cache/news.json`, `cache/dinner-history.json`, `logs/chat.jsonl`, `logs/search.jsonl`.

Perplexity key: open **Settings** in the browser, paste the key, press **Test key**. Then:

```bash
ls -l ~/elsa-data/secrets.json            # must show -rw------- (600)
grep -r "pplx-" ~/elsa-data/logs/ || echo "key not in any log"
```

## Phase 5 gate

- [ ] `pytest -q` passes on the Pi.
- [ ] `run_chat_eval.py`: answers correct, nothing invented; first-token time recorded.
- [ ] Lowest free RAM while Qwen answers is at least 300 MB (printed by `run_chat_eval.py`;
      also `free -m` while chatting).
- [ ] Harness rerun with 9 tools recorded next to run 2.
- [ ] Ollama stopped (`sudo systemctl stop ollama`): chat says "Ollama is not running",
      the briefing still appears ("written without Qwen"). Start it again afterwards.
- [ ] Briefing: Refresh works; next morning the dashboard shows a fresh briefing instantly.
- [ ] Dinner "Suggest another" changes the idea; News shows BBC headlines.
- [ ] Web search: works with a valid key; clear messages with no key, a wrong key, no internet.
- [ ] `secrets.json` is 600 and stays 600 in the backups (`ls -l ~/elsa-backups/*/secrets.json`).

## Starting fresh (remove the test data) and onboarding

Removes the sample/test entries and shows the first-time questions again. A backup is made
first; preferences.md, the Perplexity key and the logs are kept.

```bash
# stop Uvicorn first (Ctrl+C)
cd ~/elsa/backend && source ~/elsa-env/bin/activate
python -m app.jobs.reset_data            # shows what it would do
python -m app.jobs.reset_data --yes      # backup, then empty calendar/reminders/expenses/notes
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Open the dashboard: the onboarding screen asks about family, monthly budget, important dates
and notes (every step can be skipped). The answers are saved in `~/elsa-data/profile.md`
and can be changed later under **Settings → Change your answers**. To undo the reset,
restore the backup it printed (see "Restoring a backup").

## Circles

Nothing to install. After `git pull`, restart the backend. The first time the Circles page is opened, the Pi creates `~/elsa-data/circles.md` with Family, Friends and Colleagues and copies the onboarding family into Family. The file is in the nightly backup.

## Food

Nothing to install. After `git pull`, restart the backend. The first time the Food page (or the morning briefing) needs it, the Pi creates `~/elsa-data/food.md` from the dinner ideas in `preferences.md`; add the rest in **Settings → Food**. Each week is planned the first time it is opened. The file is in the nightly backup.

## Voice (computer only for now)

A mic button in the Ask bubble (VOICE.md). Cactus Whistle on the Pi writes down what was said,
the text is typed into the box, and nothing is sent until **Ask** is pressed. Whistle comes with
`cactus-needle` 3.2.8, which is already installed; only its weights (17 MB) are downloaded once.

```bash
# stop Uvicorn first (Ctrl+C)
cd ~/elsa && git pull
cd backend && source ~/elsa-env/bin/activate
HF_HUB_OFFLINE=0 python scripts/check_whistle.py --download   # once
python scripts/check_whistle.py                               # load time, memory, speed, Needle too
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

- The dashboard's **System** tile shows **Voice: Loaded**. "Failed to load" means the weights
  are missing: run the `--download` line above. `SPEECH_ENABLED=0` in `backend/.env` turns
  voice off.
- Optional: record a few sentences as 16 kHz mono WAV with a `.txt` of what was said next to
  each, copy them to `~/clips`, and run `python scripts/check_whistle.py --clips ~/clips` to see
  the time per clip and the words it got wrong.

### On the computer (Edge or Chrome)

Browsers only allow the microphone on secure pages: `https://` or `localhost`.

- **`http://localhost:5173`** (the dev server on the laptop): nothing to set up.
- **Any other address** (`http://192.168.1.50:5173`, or Elsa opened from another computer):
  1. Open `edge://flags/#unsafely-treat-insecure-origin-as-secure` (Chrome:
     `chrome://flags/#unsafely-treat-insecure-origin-as-secure`).
  2. Type the address exactly as it appears in the address bar, e.g. `http://192.168.1.50:5173`
     (several addresses: separate them with commas).
  3. Set it to **Enabled** and press **Restart**.
- The first tap on the mic asks for permission: choose **Allow**. If it was blocked, click the
  lock (or ⓘ) left of the address → **Permissions for this site** → Microphone → Allow, and
  reload. The list of sites is in `edge://settings/content/microphone`, which is also where the
  microphone to use is chosen.
- Windows 10: **Settings → Privacy → Microphone**: turn on "Allow apps to access your microphone"
  and "Allow desktop apps to access your microphone".

Using it: tap the mic, speak (up to 15 s), tap again (Esc cancels). "Writing it down…" shows
while the Pi works (about a second per sentence on the laptop; `check_whistle.py` shows the
Pi's time). Then the text is in the box: correct it if needed, and press Ask. English only.

## Look, wallpapers and the tablet display

Everything is set on the **Settings** page and saved on the Pi in `~/elsa-data/appearance.json`,
so a change made on the phone also reaches the tablet (within 5 minutes, or on reload).

- **Wallpaper**: six built-in scenes that change with the time of day, or your own photo
  (JPEG/PNG/WebP up to 10 MB, kept in `~/elsa-data/wallpapers/`). Photos are not in the
  nightly backup; keep your own copy.
- **Theme** (per device): Auto is dark from 22:00 to 06:00.
- **Home screen**: the greeting name, 12/24-hour clock, the important-dates banner, the news
  ticker, and for each tile: on the home screen, behind a round button (popup), or off.

### A tablet as a home display

1. Open `http://<pi-address>:8000/display` on the tablet (Chrome: ⋮ → *Add to Home screen*
   gives a full-screen icon).
2. Settings → Tablet display → turn on **Use this device as a home display**. After the chosen
   idle time it returns to the display by itself.
3. Set the tablet's screen timeout to "never" while charging (Android: Developer options →
   *Stay awake*), or use a kiosk browser. Browsers only let pages keep the screen awake over
   https, which the Pi does not use.


## Reading receipts (Expenses → Add a receipt)

Photos are read on the Pi with Tesseract; PDFs with text need only `poppler-utils` (already there).

```
sudo apt install tesseract-ocr tesseract-ocr-swe tesseract-ocr-eng
~/elsa-env/bin/pip install pillow==11.1.0
sudo systemctl restart elsa
```

`tesseract --list-langs` should list `eng` and `swe`. Settings → Frontier model has an optional
"Read my receipts" switch that sends the picture to the frontier model instead.
