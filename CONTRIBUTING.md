# Contributing to Elsa

Thank you for helping. Bug reports, ideas and pull requests are all welcome.

## Before you start

- For anything bigger than a small fix, open an issue first, so we can agree on the idea.
- Run the demo (see the README) to see how Elsa behaves today.

## The rules Elsa is built on

1. **The model proposes, the code decides.** A model (Needle, Qwen or a cloud model) may only
   suggest an action and its values. Code checks every value, works out dates and totals, and
   finds the one item meant.
2. **Anything that saves or changes data shows a Yes / Cancel card first.** Reads may answer
   right away.
3. **Data stays in readable Markdown files.** A line that can't be read becomes a warning and
   is never dropped.
4. **Nothing private leaves the machine without a switch** the user turned on. Secrets never
   appear in logs or API responses.
5. **Plain words in the interface.** Short sentences that say what happens.

## Adding something Elsa can do

1. Describe the action for the model in `backend/app/ai/model_tools.py` (and for Needle in
   `app/ai/tools.py`, if it should work offline).
2. Turn the proposal into a checked decision in `app/services/commands.py`, and show a card
   for anything that writes.
3. Add tests: the sentence, what the model proposes, what code makes of it, and what is
   saved on Yes.

## Checks

```bash
cd backend
ruff check app tests scripts && ruff format --check app tests scripts
pytest -q

cd frontend
npx prettier --check src && npx tsc -b && npx eslint src && npx vitest run
```

After changing the API, run `python -m app.export_openapi` (in `backend`) and then
`npm run gen:api` (in `frontend`).

By contributing, you agree that your work is published under the [MIT licence](LICENSE).
