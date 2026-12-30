# The Elsa demo video

Everything needed to make Elsa's launch video: the screenshots, the shot list with captions, and
two ways to turn them into a video.

- **Option A, no GPU (do this first):** Claude Code with Remotion and its official Agent Skills.
  Remotion is a free tool that makes videos from React code; the skills teach Claude Code how to
  use it. You describe the video in words, Claude Code writes the code and renders the MP4.
- **Option B, with a GPU (try after A):** local AI video models (Wan 2.2 or LTX-2 in ComfyUI)
  for a few short scenes without text, added to the option A video.

This file is written so it can be used on another computer, in a new Claude Code chat. Open the
chat in this folder and say: *"Read demo-video/README.md and do option A."*

## What's in this folder

| Path | What it is |
|---|---|
| `frames/` | 36 screenshots of the web app at 3840×2160 (4K), numbered in story order |
| `social-preview.png` | The 1280×640 image for GitHub → Settings → General → Social preview |
| `telegram-shots/` | 15 phone screenshots of one day with Elsa in Telegram (`01_…` to `15_…`), listed in its README |
| `telegram-maker/` | Makes those screenshots again from Elsa's real code, if the wording changes |
| `music/` | One royalty-free track goes here as `music.mp3` |
| `gpu-clips/` | Clips made with option B go here |
| `start-telegram-demo.ps1` | Starts Elsa on the demo family, for the Telegram shots |
| `remotion/` | Made in option A: the video project (not there yet) |

**Rules for everyone working on the video:**

- Only the **made-up demo family** (Alex, Sara and Mia) may appear. Never real names, real data,
  a real bot or a real address.
- `telegram-demo/` (the demo's data, with the bot token and API key) is never committed. The
  `.gitignore` here already excludes it, and all video files.
- The finished video goes in a **GitHub Release** (or straight to LinkedIn and X), not in git.
  The 3 GIFs for the main README go in `docs/images/`, each under 10 MB.

## Step 0: get the repo on the other computer

```powershell
git clone https://github.com/usman-aicoder/elsa.git
cd elsa
```

You need **Git**, **Node.js 22 LTS** (check with `node -v`), and **Claude Code**. Python 3.11+ is
only needed for the Telegram demo in step 1.

## Step 1: the Telegram shots

**Done already:** `telegram-shots/` has 15 shots of one day in Telegram. They show the briefing,
the health check-in, a card and Yes, water, money, tomorrow, the shopping list, a reminder and
the report card. They were made from Elsa's real messages by `telegram-maker/`. The video can be
made from them alone, so skip to the shot list.

**Optional, real phone shots:** for what the maker can't show, take real screenshots. That's a
receipt photo, a voice message, or calories from a sentence like "Dinner: chicken soup and two
breads". Take them from **Elsa on the demo family with a new bot**, never from a bot that has
your real data.

1. **Set up once** (only on a new computer):

   ```powershell
   cd frontend; npm ci; npm run build; Copy-Item -Recurse dist ..\frontend-dist; cd ..
   cd backend; python -m venv .venv; .venv\Scripts\pip install -r requirements.txt; cd ..
   ```

2. **Start the demo:**
   `powershell -ExecutionPolicy Bypass -File demo-video\start-telegram-demo.ps1`.
   Then open http://localhost:8000. The first time, it makes the demo data in
   `demo-video\telegram-demo`.
3. **Make a new bot:** in Telegram, message @BotFather and send `/newbot`. Name it **Elsa** and
   pick a username such as `elsa_demo_home_bot`. Paste the token into **Settings → Telegram**.
   Send the bot the pairing code shown, then set **who this chat is for: Alex**.
4. **Add the cloud model:** in **Settings → Frontier model**, choose OpenAI or Anthropic and
   paste a key. Switch on **sentences**, **answers**, **receipts** and **food photos**. The demo
   has no Needle, so the cloud model reads every sentence. It costs cents.
5. **Make the phone tidy:**
   - Turn on Do Not Disturb and use the same theme for every shot.
   - The chat header must show the name "Elsa".
   - Crop the status bar later, or keep it the same in every shot.

**Send these, and take a screenshot each time:**

| Shot | Send | Screenshot |
|---|---|---|
| T1 (spare) | `hi Elsa` | the guide with its topics |
| T2 | `Dentist tomorrow at 9` | the card with ✓ Yes / ✗ Cancel |
| T3 | press ✓ Yes | the "✓ Saved" answer |
| T4 | a photo of a grocery receipt | the items with their buttons |
| T5 | `Dinner: chicken soup and two breads` | the calorie estimate card |
| T6 | `remind me at <3 minutes from now> to call Sara`, then press Yes | the reminder arriving 3 minutes later, with Done / Snooze |
| T7 (spare) | `what's on this week?` | the week list |
| T8 (spare) | `how much did I spend this month?` | the total by category |

For the receipt (T4), use one with no card number or name on it, or crop those out. It goes to
the cloud model because the receipts switch is on.

**Afterwards:**

- Save the shots in `demo-video/telegram-shots/` as `T4_receipt.png`, `T5_calories.png` and so
  on.
- Remove the API key in Settings, or start once with `-Fresh`, which deletes the demo data with
  the key and the token.

## The shot list (about 75 seconds, 16:9)

Most people watch muted, so **every shot has its caption on screen**. Shots marked **TG** are
files in `telegram-shots/`; everything else is a file in `frames/`.

| # | Shot | Seconds | Caption on screen |
|---|---|---|---|
| 1 | `01_title` | 3 | (the card itself) |
| 2 | **TG** `01_morning_checkin` | 3.5 | Every morning: your day and your goals, in Telegram. |
| 3 | `02_home` | 3 | Everything for today on one screen. |
| 4 | `03_card_talk` | 2.5 | (the card itself) |
| 5 | **TG** `05_card_coffee` | 3 | Just write it in Telegram. |
| 6 | **TG** `06_card_saved` | 2 | Saved, and in your calendar. |
| 7 | `09_card_yes` | 2.5 | (the card itself) |
| 8 | `10_chat_move_1_typed`, `11_chat_move_2_answer`, `12_chat_move_3_saved` | 2 each | Change things the same way. |
| 9 | **TG** `09_expense_saved`, **TG** `10_money_this_month`, `15_expenses` | 2.5, 2.5, 3 | Where the money goes. |
| 10 | **TG** `02_breakfast_plan`, **TG** `03_breakfast_logged` | 2.5, 2.5 | Meals from your plan, logged with one tap. |
| 11 | `16_chat_dinner_1_typed`, `17_chat_dinner_2_answer`, `18_chat_dinner_3_saved`, `19_food` | 2, 2, 2, 3 | A week of meals, with calories. |
| 12 | **TG** `12_shopping_card`, `23_groceries` | 2.5, 3 | The shopping list writes itself. |
| 13 | **TG** `07_water_and_break`, `26_health`, `27_health_alex` | 3, 3, 3 | Health for the whole family. |
| 14 | **TG** `14_reminder_due` | 3 | Reminders that find you. |
| 15 | **TG** `15_report_card` | 3.5 | A report card every night. |
| 16 | `28_circles` | 2.5 | Birthdays never missed. |
| 17 | `29_card_private`, `30_settings_frontier` | 3, 2.5 | (the card) / The cloud model is optional, with a switch for each use. |
| 18 | `32_home_dark`, `33_phone_home`, `35_tablet_display` | 2 each | Light, dark, phone, kitchen tablet. |
| 19 | `36_outro` | 4 | (the card itself) |

The Telegram shots are tall phone pictures. Show them in a phone outline in the middle of the
16:9 frame. For a long message (the check-in, the report card), slowly scroll from the top of the
picture to the bottom.

**Spares for a longer cut:**
- `frames/`:
  - `04_chat_hello_1_typed`, `05_chat_hello_2_answer`: the "hi Elsa" guide;
  - `06_chat_week_1_typed`, `07_chat_week_2_answer`, `08_calendar`: the week and the calendar;
  - `24_chat_steps_1_typed`, `25_chat_steps_2_answer`: steps;
  - `31_settings_telegram`, `34_phone_food`.
- `telegram-shots/`: `04_hi_elsa_guide`, `08_water_logged`, `11_whats_on_tomorrow`,
  `13_shopping_list`.
- Your real shots, if you take them: the receipt photo and calories from a sentence.

**The look:** background `#f6f3ee` with soft corner glows (`#fde7c7` top right, `#cfe8f7` bottom
left), text `#0f172a`, secondary text `#334155`, the Elsa blue `#0369a1`. Headings in
**Fraunces**, everything else in **Inter** (both free on Google Fonts). The title and message
cards in `frames/` already use this look.

**Known flaw:** in `11_chat_move_2_answer`, the briefing box says "No briefing yet today". Shot
12 is fine. Crop or zoom past it if it shows.

## Option A: no GPU (do this first)

Claude Code writes a Remotion project and renders the video on the CPU. You don't write code;
you describe changes in words.

**Licence:** Remotion is free for individuals and for companies of up to 3 people. Larger
companies need a company licence.

### Setup (about 20 minutes, once)

```powershell
cd demo-video
npx create-video@latest
```

Answer the questions:
- folder name: `remotion`;
- template: **Blank** (TypeScript);
- say yes if it offers to add the **Agent Skills** or Tailwind.

Then:

```powershell
cd remotion
npm install
npx remotion skills add          # adds Remotion's official skills for Claude Code
npm i @remotion/google-fonts @remotion/transitions
```

If `npx remotion skills add` fails, use `npx skills add remotion-dev/skills` instead. One guide
says the skills tool needs Node 22.20 or newer.

**Restart Claude Code** in `demo-video/remotion` so it loads the new skills.

Copy the material into the project's `public/` folder. Git ignores these copies.

```powershell
New-Item -ItemType Directory -Force public | Out-Null
Copy-Item -Recurse ..\frames public\frames
Copy-Item -Recurse ..\telegram-shots public\telegram-shots
Copy-Item -Recurse ..\music public\music
```

### The prompt for Claude Code

Paste this into the new chat:

> Read `../README.md` (the Elsa demo video plan). Using the Remotion skills, build these
> compositions in this project:
>
> 1. **`ElsaDemo`**, 1920×1080 at 30 fps. Follow the shot list and seconds in the README, with the
>    captions on screen. The frames are in `public/frames` (4K, so scale them down). Give each
>    frame a slow zoom of about 5%. On the card frames (`01`, `03`, `09`, `29`, `36`), skip the
>    caption, because the card is the message.
>    - Captions: a rounded white bar near the bottom, Inter, about 44 px, colour `#0f172a`. Fade
>      each one in and out.
>    - Between shots: a 0.3 s cross-fade with `@remotion/transitions`. Within a chat sequence
>      (typed → answer → saved), use a quick 0.15 s fade, so it reads as one moment.
>    - Telegram shots (`public/telegram-shots/*.png`, 1236×2676): phone screenshots in a simple
>      phone outline, centred on the background from "The look", as tall as the frame allows.
>      For the long ones (`01_morning_checkin`, `15_report_card`), pan slowly from the top of
>      the picture to the bottom. If a file is missing, show a placeholder card with its name
>      instead, so the video still renders.
>    - Music: if `public/music/music.mp3` exists, play it at about 30% volume, fading in over 1 s
>      and out over 2 s.
> 2. **`ElsaDemoFeed`**, 1080×1350 (4:5) for the LinkedIn feed. The same shots, with each frame
>    filling the width and the caption above it.
> 3. Three GIF compositions, 960×540 at 15 fps, 6–8 s each, under 10 MB:
>    - **`GifTelegramCard`**: Telegram `05_card_coffee` → `06_card_saved`;
>    - **`GifMoveDentist`**: frames 10 → 11 → 12;
>    - **`GifDinner`**: frames 16 → 17 → 18 → 19.
>
> Put the shot list in one data file, `src/shots.ts`, so seconds and captions are easy to change.
> When it builds, render stills at a few key frames with `npx remotion still` and look at them:
> captions must not cover the card in a shot, and nothing may be cut off. Then render all
> compositions to `out/`.

### Preview, render and change

```powershell
npx remotion studio                                   # preview in the browser, scrub the timeline
npx remotion render ElsaDemo out/elsa-demo.mp4
npx remotion render ElsaDemoFeed out/elsa-demo-feed.mp4
npx remotion render GifTelegramCard out/telegram-card.gif --codec=gif
npx remotion render GifMoveDentist out/move-dentist.gif --codec=gif
npx remotion render GifDinner out/dinner.gif --codec=gif
```

Watch the MP4 once with sound. Then ask for changes in plain words, for example:
- "shot 7 is too fast";
- "make the captions bigger";
- "start with the Telegram shot".

The first render takes a few minutes. After a change, Claude Code renders again.

## Option B: with a GPU (AI clips, try after option A)

Local AI video models turn a picture or a sentence into a short moving clip. **Use them only
for scenes without text or app screens**, such as an opening shot of a Raspberry Pi on a kitchen
shelf. These models redraw every frame, so text, cards and numbers come out warped or made up.
That would show viewers an app that doesn't exist, so **never animate the app screenshots this
way**. The option A video stays the base, and the clips are added to it.

### What you need

- An **NVIDIA GPU**. Check its memory with `nvidia-smi`. Guides give:
  - about **24 GB** for Wan 2.2 (the 5B model);
  - about **20–32 GB** for LTX-2;
  - less with **Wan2GP**, which is made for smaller cards.
- **ComfyUI** (the Windows desktop app from comfy.org). It has ready workflows ("templates")
  for both models and downloads the model files for you.

| Model | Licence | Notes |
|---|---|---|
| **Wan 2.2** (Alibaba) | Apache 2.0, commercial use allowed | The safest licence; good detail |
| **LTX-2** (Lightricks) | Community licence; one guide says it's free under $10M revenue | Fast; can make sound too |

Check the current licence on each model's Hugging Face page before publishing.

### Steps

1. Install ComfyUI Desktop and open **Templates → Video**. Pick **Wan 2.2 text-to-video** or
   **image-to-video**, or the LTX-2 one. Let it download the model.
2. Make 2–3 clips of about 5 seconds each, at 1280×720 or larger, with prompts like these:
   - "A small Raspberry Pi computer on a wooden kitchen shelf, warm morning light, a plant
     nearby, slow camera push-in, shallow depth of field, no text"
   - "A phone lying on a kitchen table lights up with a new message, soft daylight, close-up,
     the screen is blurred, no readable text"
   - "A family kitchen in the morning, coffee cup, calendar on the wall out of focus, calm,
     cinematic"
3. Keep only clips with no people's faces, no brand logos and no readable text. Save them as
   `demo-video/gpu-clips/intro.mp4` and so on.
4. Back in option A, copy them in with
   `Copy-Item -Recurse ..\gpu-clips public\gpu-clips`. Then ask Claude Code: *"Open `ElsaDemo`
   with `public/gpu-clips/intro.mp4` for 3 seconds, behind the title card, and fade into the
   home screen."*

## When the video is done

- Upload `elsa-demo.mp4` to the **v0.1.0 GitHub Release** and post it on LinkedIn and X.
- Put the 3 GIFs in `docs/images/` and show one near the top of the main README.
- Keep `src/` from the Remotion project in git, so the video can be updated after a change.
  `node_modules`, `public/` copies and `out/` stay out.
- This folder can stay as material for contributors or be removed later. `git rm -r demo-video`
  removes it from the repo, but the 40 MB of frames stay in the git history.

## Sources

- Remotion Agent Skills: https://www.remotion.dev/docs/agents/skills
- Remotion licence: https://www.remotion.dev/license
- Wan 2.2: https://huggingface.co/Wan-AI
- LTX-2 in ComfyUI: https://docs.comfy.org/catalog/models/ltxv/ltx-2
- Local AI video compared: https://insiderllm.com/guides/local-ai-video-generation/
- Wan2GP: https://huggingface.co/vidfom/wan2gp/blob/main/README.md
