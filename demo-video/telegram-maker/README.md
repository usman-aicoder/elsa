# Telegram shot maker

Makes the phone screenshots in `../telegram-shots/` again, for example after Elsa's wording
changes or to add a new message.

1. **The chat:** Elsa's real code runs on the demo family with a fake Telegram, through one day
   (07:00 briefing to 21:30 report card), and every message is saved to `out/scenes.json`.
   - Python, from the repo's `backend` folder, with the backend installed (see step 1 in
     [../README.md](../README.md)):

     ```powershell
     .venv\Scripts\python ..\demo-video\telegram-maker\make_chat.py ..\demo-video\telegram-maker\out
     ```

2. **The pictures:** each scene becomes a 1236×2676 phone screenshot in a dark,
   Telegram-like style. This needs Node and Google Chrome (the path is at the bottom of
   `render.cjs`). In this folder:

   ```powershell
   npm i --no-save puppeteer-core
   node render.cjs out\scenes.json ..\telegram-shots
   ```

**To change the day**, edit the bottom half of `make_chat.py`:
- `say("…")` is a message from Alex;
- `tap("✓ Yes")` presses a button;
- `tick(hh, mm)` moves the clock and lets Elsa send what is due;
- `shot("name")` saves a screenshot.

A new typed sentence that needs the model also needs a line in `SCRIPT`: the action Needle
would choose for it.

**Honest labelling:** these are rendered pictures of Elsa's real messages, not photos of a
phone. That's fine for a demo video, but don't call them "real screenshots". Take real ones
for anything that needs a model reply this maker can't run, such as a receipt photo, a voice
message or calories from a sentence.
