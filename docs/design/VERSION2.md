# Elsa version 2: Ask Elsa as the one way in

**Status: parked (2026-11-01).** This is a plan only. Nothing here is built. Read it again, answer the open decisions in §8, then start with §7 step 1.

- `version-1` (GitHub): everything up to "Circles: appointments, meetings, trips and visits" (b9bf031). This is the working version to go back to.
- `version-2`: starts from the same point plus this file. Version 2 work goes here.

---

## 1. Goal

There is only **Ask Elsa** (the chat bubble), typed or spoken. I ask a question or tell Elsa something, and **Needle decides** what happens:

- **use a tool** (save something, or answer from my data in code)
- **give it to Qwen** to answer from my data
- **search the web** with Perplexity

The rule from version 1 stays: **the model proposes, the program decides.** No model writes a file. Every save is a card I confirm.

---

## 2. How version 1 works

### 2.1 Three ways in, three different brains

| Where I type | What runs | Problem |
|---|---|---|
| Home command box (`ChatPanel`) → `POST /api/command` | Code checks → **Needle** → card / code answer / Qwen / web card | The only place Needle is used |
| Ask bubble, "My data" (`AskWidget`) → `POST /api/chat` | Meal-sentence check (`/api/food/wish`) → **Qwen** directly | "Remind me…" here cannot save anything. Qwen just says it can't |
| Ask bubble, "Web" → `POST /api/search` | **Perplexity** directly | I choose the route, not Elsa |

The morning briefing (`services/briefing.py`) collects facts in code, and Qwen writes the summary. Code writes it if Qwen is down.

### 2.2 The command pipeline (`/api/command`): reused in version 2

```
sentence
 ├─ food_words.parse()      meal sentences → meal card, no Needle
 ├─ guard.unsupported()     edit / delete / "don't…" → refused, no Needle
 ├─ NeedleRouter.propose()  Needle.complete(): schemas only, stateless, auto_date off,
 │                          one engine lock shared with Whistle
 │                          tools.to_elsa(): Needle-style names → Elsa names
 ├─ decision.decide()       refuse < 0.1 · reads auto ≥ 0.4 · notes auto ≥ 0.7 ·
 │                          add_event / add_reminder / log_expense / web_search always a card
 ├─ pipeline.after_needle() a question with no call or low confidence → ask_assistant (Qwen)
 ├─ grounding.ground()      puts back "every", a leading "the", a named category
 └─ Commands._card / _read  when.py resolves dates; Save → confirm() → Actions → writer
                            each step goes to logs/commands.jsonl
```

Tools today (`app/ai/tools.py`): `add_event`, `add_reminder`, `log_expense`, `add_note`, `list_events`, `expense_summary`, `get_briefing`, `ask_assistant`, `web_search`.

### 2.3 How the `.md` files reach the AI

- Files in `~/elsa-data/` are parsed into Pydantic models (`storage/parsers.py`, `circles.py`, `food.py`, `profile.py`). `DataStore` caches them until the file changes. `store.events()` merges `calendar.md` with the dated Circles events.
- **Needle** sees no data. It gets the sentence, the tool schemas, and the expense categories from `preferences.md`.
- **Qwen** gets `context.build_context()`: facts computed in code (totals, dates, "tomorrow"), with caps (25 events, 30 expenses, 15 notes, 30 people). It never gets phone numbers, person notes or event notes.
- **Whistle** gets names as hints (circles, family, foods, categories).
- **Writes** only go through `services/*` → `writer.edit_lines()` (atomic, locked, one line per entry with an id).

### 2.4 Measured

- **Needle harness** (`scripts/run_harness.py`, 40 sentences, Pi 4)
  - Run 3: 31 pass, 4 ask, 5 fail, no critical failures, mean 2.5 s.
  - Known misses: "Book padel on Sunday from 10 to 11" gives no call; weather and dinner come back with low confidence; "Show me this week" gives no call.
- **Qwen chat eval** (`scripts/run_chat_eval.py`, 10 questions): **not run on the Pi yet, no numbers.**

### 2.5 Weak spots found while reviewing

1. The Ask bubble never uses Needle, so commands typed or spoken there can't be saved.
2. Qwen always gets **all** facts, whatever the question. Most of Qwen's time on the Pi 4 is probably spent reading the prompt, not writing the answer (not measured).
3. The first line of the facts has the time to the minute (`context.py`: "time HH:MM"). The prompt start changes every minute, so Ollama can't reuse the prompt it already read.
4. No `keep_alive` is sent, so Ollama unloads Qwen after 5 idle minutes. The next question pays the load time from the SD card.
5. Ollama's prompt token counts and timings aren't logged, so we can't see where the time goes.
6. Questions code could answer exactly ("how much this month") can still reach Qwen.
7. Needle has no tool for Circles events, meal plans or a list of reminders. Meals only work through a code pattern.

---

## 3. Version 2 design

```
Ask Elsa (typed or spoken)
  → POST /api/ask   one stream of events: stage → card / answer text / web result
     1. code first (as v1)   guard → refusal · food_words → meal card
     2. Needle               one tool call
     3. decide()             confidence rules (as v1)
     4. route
        a) save          add_event, add_reminder, log_expense, add_note,
                         add_circle_event, plan_meal
                         → card in the chat → Save → /api/command/confirm (as v1)
        b) exact answer  list_events, expense_summary, list_reminders, get_briefing
                         → answered in code, shown straight away
        c) fuzzy answer  ask_about(question, topic)
                         → build_context(only that topic) → Qwen streams
        d) web           web_search → Perplexity → answer + sources
        e) not understood
                         question → Qwen with all facts
                         otherwise → "I didn't get that" + example sentences
```

### 3.1 What's new

1. **`POST /api/ask`**, one streamed endpoint.
   - The backend makes the whole decision.
   - Today the browser gets "ask" back from `/api/command` and then calls `/api/chat` itself.
   - The stream sends stages ("Understanding…", "Looking in your data…", "Searching the web…") and then the result.
2. **`ask_about(question, topic)` replaces `ask_assistant`.**
   - Topics: `money`, `calendar`, `people`, `food`, `notes`, `weather`, `general`.
   - `build_context(sections=…)` builds only the facts for that topic, so the prompt is shorter, Qwen is faster and there's less to confuse a 0.5B model.
   - An unknown topic or a wrong guess falls back to `general` (all facts, like v1).
3. **New tools:** `add_circle_event`, `plan_meal`, `list_reminders`.
4. **Code answers first:** exact questions never go to Qwen.
5. **Ways to switch route:**
   - When Qwen's answer is "I don't have that in your data", it gets a **"Search the web instead"** button.
   - A web result gets a **"Look in my data instead"** button.
6. **Ask bubble:**
   - The "My data" / "Web" switch goes (or becomes a small override, see §8).
   - Cards appear inside the conversation.
   - Voice now works for commands too.
7. **Home command box:** removed, or turned into a shortcut that opens Ask (see §8).

### 3.2 What stays unchanged

`guard`, `food_words`, `decision`, `grounding`, `when`, cards and `confirm()`, `_pending`, `Actions`, `writer`, the Perplexity client, the trace log, Whistle and the privacy rules.

---

## 4. Qwen speed and quality (can be done without the rest of version 2)

1. **Reusable prompt start:** move "time HH:MM" out of the system message, into the question message or the end of the facts.
2. **Keep the model loaded:** send `keep_alive` (for example `30m`). It keeps about 400 MB in RAM while loaded, so check the memory budget on the 2 GB Pi.
3. **Facts per topic:** see §3.1 item 2.
4. **Measure:**
   - log `prompt_eval_count`, `prompt_eval_duration`, `eval_count` and the time to the first word for each answer
   - run `run_chat_eval.py` on the Pi
5. **Distil Qwen, only if the eval still shows wrong answers after 1–4.**
   1. Generate made-up data files, plus questions whose correct answers code can compute.
   2. A large teacher model writes the answers, using made-up data only, **never my real data**. Keep only the answers that match the computed facts.
   3. LoRA-train `qwen2.5:0.5b`, or a smaller student (270–360M), on the laptop or a rented GPU.
   4. Quantize to 4-bit GGUF and load it with an Ollama Modelfile.
   5. This improves quality and lets the rules text get shorter. It doesn't reduce prompt reading time unless the facts also get shorter.

## 5. Needle fine-tune (Phase 6, more useful with version 2)

- **Train on Elsa's own tool names and arguments.** This removes `to_elsa()` and the Needle-style renames.
- **Training data:**
  - the route test set (§6)
  - many ways of saying each command
  - the current misses
  - plenty of "no call" examples: edit, delete, negation, small talk
- **Keep the confidence head.** Without it, `cactus-needle` reports confidence as missing. `decide()` then turns every read into a card and skips the low-confidence refusal. The harness must check for this.
- **Try a smaller ladder depth for speed.** The goal is well under 1 s per sentence on the Pi, down from 2.5 s. Measure it with the harness.
- When there are many tools, look at `tool_index_path`.

---

## 6. Tests and gates

- **Route test set:** about 60 sentences, each labelled with its route: save (tool) / exact (tool) / `ask_about(topic)` / web / refuse. Include sentences that look like each other across routes, for example "when is Sara's birthday" (data) next to "when is Midsummer" (web).
- **Scores:** route accuracy for each route, topic accuracy for `ask_about`, and end-to-end time for each route on the Pi (Needle + Qwen to the first word).
- **Gate before switching Ask over:**
  - no critical route errors: a save that was never asked for, or personal data sent to the web without a card
  - route accuracy and timings no worse than v1 on the same sentences
- The existing harness (`command_set.yaml`) and chat eval (`chat_questions.yaml`) keep running.

## 7. Order of work

1. **Baseline on the Pi:**
   - Needle harness and Qwen chat eval
   - Ollama timing log (§4.4)
   - write the route test set
2. **Qwen quick wins** (§4.1–4.2) and facts per topic (§4.3).
3. **Backend:** `/api/ask` streaming, `ask_about(topic)`, routes a–e, a route harness.
4. **Ask bubble:**
   - one box with cards in the chat
   - stages while it works
   - "Search the web instead" and "Look in my data instead"
   - home command box removed or redirected
5. **New tools:** `add_circle_event`, `plan_meal`, `list_reminders`.
6. **Needle fine-tune** (§5).
7. **Qwen distillation** (§4.5), only if still needed.

## 8. Open decisions

1. **Web search:** always a one-tap card before anything goes to Perplexity (the safe option, as v1), or send automatically when code finds no names from Circles, family or profile in the query?
2. **Home command box:** remove it, or keep it as a shortcut that opens Ask Elsa?
3. **Manual "Web" override in the Ask bubble:** keep it, or always let Needle decide?
4. **Follow-up questions:**
   - Needle is stateless, so "and last month?" or "move it to 5" won't work.
   - Proposal: single questions for commands. Qwen gets the last 1–2 exchanges.
5. **Several requests in one sentence** ("add dentist Friday and remind me to buy milk"): do the first and say so, or refuse and ask for one at a time?

## 9. Risks

| Risk | What to do |
|---|---|
| Slower answers: data questions now pass through Needle (~2.5 s) before Qwen | Facts per topic, `keep_alive`, reusable prompt start; a smaller fine-tuned Needle later. Measure before switching |
| Needle routes a question to the wrong place | Route test set and gate; the "instead" buttons; `general` as the fallback topic |
| Personal data sent to the web | Keep the web card unless decision 8.1 changes it; never send phone numbers or notes (as v1) |
| Fine-tune loses the confidence head | Harness check; keep the v1 weights to go back to |
| More RAM with Qwen kept loaded and Whistle + Needle in the backend | Check RSS on the Pi before choosing the `keep_alive` time |
