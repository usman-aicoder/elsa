# Voice — ask Elsa by speaking

A microphone button in the **Ask bubble**. I speak, Elsa types what she heard into the box, I read it, correct it if needed, and press Ask. Speech is turned into text on the Pi by Cactus **Whistle**; nothing leaves the home network.

Status: **built** on `design-refresh` (2026-11-01), computer only. Tested on the laptop with the real Whistle (§6); the Pi's speed is measured with `scripts/check_whistle.py`. Next: my feedback round (§7). Phones and tablets come later (§8).

---

## 1. Goals and non-goals

### Goals
- **Speak instead of type** in the Ask bubble, on the computer (Edge or Chrome).
- **The text is a draft:** what Whistle heard goes into the box. Nothing is sent until I press Ask, so I can fix a misheard word first.
- **Everything after that is unchanged:** a spoken question is a typed question. The same checks, cards and Save buttons apply.
- **Private:** audio is turned into text on the Pi and never stored, logged or sent anywhere.
- **Improve from feedback:** a first version to try, then fixes based on what I report (§7).

### Non-goals (for now)
- Phones and tablets (they need HTTPS on the Pi, §8).
- Sending on its own when I stop speaking.
- Talking back (text to speech).
- A wake word or a microphone on the Pi itself.
- Swedish or Urdu (Whistle does not support them).
- Voice in the home command box (the Ask bubble first).

---

## 2. Why Whistle

- **Already installed:** Whistle ships in `cactus-needle` 3.2.8 (`needle.Whistle`), the version on the Pi. It runs on Needle's engine; Cactus documents one engine holding both models. The weights (`whistle.cact`, 16.9 MB) come from `Cactus-Compute/whistle` on Hugging Face, are downloaded once to `~/.cache/cactus-needle/whistle/`, and are used offline after that.
- **Small:** about 50 MB more memory on the laptop with Whistle loaded (§6).
- **Hints:** `keywords=[...]` makes it favour words it would otherwise miss.
- **Licence:** Apache-2.0.
- **Languages:** English, German, French, Spanish, Italian, Dutch, Polish. Elsa forces English, so it never guesses a wrong language.

---

## 3. How it works

```
[mic] → record (max 15 s, browser call-processing off) → 16 kHz mono WAV, made in the browser
   → POST /api/voice/transcribe → Whistle on the Pi (English, with hints) → tidy → {text, seconds, ms}
   → the text is typed into the Ask box → I read it, correct it → Ask
   → the normal Ask path, as if I had typed it
```

**Only speech to text.** Needle can also take audio directly and return tool calls, but then the audio reaches Needle before our checks in code (refusing change/delete/negation, food sentences, restoring dropped words). Whistle is used only to make the text.

**One engine, one call at a time:** Whistle and Needle share the engine, which is not thread-safe, so Whistle waits on Needle's lock (`NeedleRouter.lock()`). Whistle is loaded first, then Needle, in the same background thread.

---

## 4. Backend

**`app/ai/speech.py`**
- Loads `needle.Whistle()` once at startup, before Needle. `/api/status` reports `speech`: loading, loaded, error or disabled (`SPEECH_ENABLED=0` in `backend/.env` turns it off). The System tile shows it as **Voice**.
- `read_wav` accepts only 16 kHz mono 16-bit PCM WAV of 0.3–30 s, read in memory.
- Transcribes with `language="en"` and the hints below.

**Hints** (`voice_keywords` in `app/api/voice.py`, at most 200):
1. Elsa's command words (`APP_WORDS` in `app/ai/spoken.py`): today, tonight, tomorrow, remind me, add, for, spent, kronor, breakfast, lunch, dinner, …
2. Names from my data: people and circle names, family, food names and expense categories.

They stay on the Pi.

**Tidy** (`app/ai/spoken.py`), applied to what Whistle heard:
- **Number words become digits** where it is clearly a number:
  - two or more number words: "two hundred and forty" → 240
  - one number word before a unit: "five kronor" → 5 kronor, "in two hours" → in 2 hours
  - after "at": "at nine" → at 9, "at nine thirty" → at 9:30
  - "this one" and "no one" stay as they are
- "200 and forty" → 240 (Whistle sometimes mixes digits and words).
- Hinted words come back capitalised ("Remind Me Tomorrow"), so they are put back in lower case. The first word keeps its capital.

**`POST /api/voice/transcribe`**
- Body: the WAV file (`Content-Type: audio/wav`), at most 1 MB.
- Answer: `{text, seconds, ms}`. Silence gives an empty text, and the bubble says "I didn't hear anything".
- Errors: 422 for a wrong format, length or file; 413 when too large; 503 when Whistle isn't loaded, with the reason.

**Privacy:** the audio is never written to disk. The log has only the clip length, the time taken and the word count, never the words.

---

## 5. Frontend (Ask bubble)

- **Mic button** next to Ask, in both modes (My data and Web).
  - Tap to start, tap again to stop. It stops by itself after **15 s**.
  - While recording: a red stop button and "Listening… N s left. Tap the mic to stop, Esc to cancel." Esc cancels without closing the chat.
  - Then "Writing it down…".
- **The text goes into the box**, added after anything already typed, with the cursor at the end, and "Check the text, correct it if needed, then press Ask." Nothing is sent.
- **Recording** (`src/voice/`): `getUserMedia` with the browser's echo cancellation and noise suppression **off**; with them on, Whistle misheard the test sentences ("to morrow at night" for "tomorrow at 9"). `MediaRecorder` records, and the browser decodes and resamples to 16 kHz mono and writes the WAV, so the Pi needs no ffmpeg. 5 s is about 160 kB.
- **Messages:**
  - An http address other than localhost: the mic shows the Edge setting to turn on (§8).
  - Microphone blocked, not found or in use by another app: says so.
  - Whistle not loaded on the Pi: the Pi's reason.
  - A Pi from before voice: "Voice needs the latest Elsa on the Pi".
  - A browser that can't record at all: no mic button.

---

## 6. Results

**Laptop, real Whistle, 2026-11-01.** Three sentences in the Windows voice, 16 kHz WAV, via `scripts/check_whistle.py`.

| Sentence | Whistle alone | With hints + tidy |
|---|---|---|
| For today lunch add fish and fries | Four to day lunch ad fish and fries. | For today lunch add fish and fries. |
| Remind me tomorrow at 9 to call Sara | Remind me to morrow at nine to call Syra. | Remind me tomorrow at 9 to call Sara. |
| I spent 240 kronor on groceries today | I spent two hundred and forty chronore engrosseries to day. | I spent 240 chronore on groceries today. |

- **Word errors:**
  - 54.5 % with name hints only
  - 22.7 % with the command words added
  - 4.5 % after tidy
- **Through Chrome** (fake microphone playing the same files, call processing off): all three came out right, including "kronor". "For today lunch add fish and fries." then gave the food card after Ask.
- **Speed:**
  - 0.6–1.2 s per 3–4 s sentence in the script
  - 1–1.9 s through the API while Chrome ran on the same laptop
- **Memory:** about 50 MB more with Whistle loaded (92 MB process; 160 MB with Needle too).
- **Other checks:** silence returns empty text, and Needle answers normally after Whistle has run in the same process.

**On the Pi:** run `python scripts/check_whistle.py` (docs/INSTALL.md → Voice) and add the numbers here.
- **Go:** a 5-second sentence takes under about 2–3 s.
- **If slower:** use fewer decoder layers, or shorter recordings (§7).

---

## 7. Improving from feedback

After trying it, I report what went wrong: misheard words, slowness, buttons in the wrong place. Likely fixes, cheapest first:
- **Missed names or shop words:** add them to `APP_WORDS` or the hints. This could become a "Words Elsa should know" list in Settings.
- **Misheard patterns:** more tidy rules, each with a test from a real example.
- **Too slow on the Pi:** fewer decoder layers (Whistle's audio depth), or a shorter limit.
- **Cut-off sentences:** a longer limit, or stopping when I go quiet (Whistle's `stream`).
- **Wanted:** voice in the home command box, a keyboard shortcut, or sending on its own.
- **Measuring many tries:** a voice harness. Read the 37 harness commands aloud, run them through Whistle and the normal path, and compare with the typed baseline (25 pass / 8 ask / 4 fail).

---

## 8. Computer now, phones later

Browsers only allow the microphone on secure pages: `https://` or `localhost`.
- **`http://localhost:5173`** (the laptop dev server): works as it is.
- **Any other http address in Edge** (Chrome is the same with `chrome://`):
  1. Open `edge://flags/#unsafely-treat-insecure-origin-as-secure`.
  2. Add the address exactly as shown in the address bar, e.g. `http://192.168.1.50:5173`.
  3. Choose **Enabled** and **Restart**.
  - This is a per-browser setting, fine on my own computer for testing.
  - docs/INSTALL.md → Voice has the permission and Windows privacy steps.
- **Phones and tablets (later):** they need HTTPS on the Pi, for example Caddy with its own local certificate installed once on each device. That also lets the tablet display keep the screen awake.

---

## 9. Open questions
- Should the mic also go in the home command box after the first round, or only the Ask bubble?
- Would a "Words Elsa should know" list in Settings be useful, or are the automatic hints enough?
