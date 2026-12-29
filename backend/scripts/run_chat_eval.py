"""Phase 5 gate: ask the real Qwen 10 questions about data-sample/ and check the facts.
Run on the Pi from backend/ (Ollama running; Uvicorn may run too, this uses its own copy):

    python scripts/run_chat_eval.py

Uses a temporary copy of data-sample/ and a fixed "now" (Fri 30 Oct 2026 14:05), so real
data is never read or changed. Prints PASS/FAIL per question, first-token and total time,
and the lowest free RAM seen while Qwen was answering (gate: >= 300 MB).
"""

import asyncio
import shutil
import sys
import tempfile
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import httpx
import psutil
import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.context import build_context, chat_messages  # noqa: E402
from app.ai.llm_adapter import LLM, LLMUnavailable  # noqa: E402
from app.config import Settings  # noqa: E402
from app.storage.store import DataStore  # noqa: E402

BACKEND = Path(__file__).resolve().parents[1]
QUESTIONS = BACKEND / "tests" / "chat_questions.yaml"
SAMPLE = BACKEND.parent / "data-sample"
NOW = datetime(2026, 10, 30, 14, 5, tzinfo=ZoneInfo("Europe/Stockholm"))


def check(answer: str, case: dict) -> list[str]:
    text = answer.casefold()
    problems = [
        f"missing one of {group}"
        for group in case.get("must", [])
        if not any(alt.casefold() in text for alt in group)
    ]
    problems += [f"invented '{bad}'" for bad in case.get("must_not", []) if bad.casefold() in text]
    return problems


async def main() -> int:
    settings = Settings()
    cases = yaml.safe_load(QUESTIONS.read_text(encoding="utf-8"))
    lowest_free = [psutil.virtual_memory().available]

    async def watch_ram() -> None:
        while True:
            lowest_free[0] = min(lowest_free[0], psutil.virtual_memory().available)
            await asyncio.sleep(0.2)

    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp) / "data"
        shutil.copytree(SAMPLE, data)
        store = DataStore(data)
        watcher = asyncio.create_task(watch_ram())
        passed, firsts, totals = 0, [], []
        async with httpx.AsyncClient() as client:
            llm = LLM(client, settings.ollama_url, settings.llm_model, settings.llm_timeout_s)
            for case in cases:
                start = time.monotonic()
                context = build_context(  # per question, as in the app: dates asked are added up
                    store, NOW, settings.currency, settings.week_start, question=case["question"]
                )
                try:
                    answer = await llm.complete(chat_messages(case["question"], context))
                except LLMUnavailable as exc:
                    print(f"Qwen unavailable: {exc}")
                    return 2
                total = (time.monotonic() - start) * 1000
                firsts.append(llm.last_first_token_ms or 0)
                totals.append(total)
                problems = check(answer, case)
                passed += not problems
                grade = "PASS" if not problems else "FAIL"
                print(f"{grade}  first {firsts[-1]:5.0f} ms  total {total:6.0f} ms  "
                      f"{case['question']}")  # fmt: skip
                print(f"      {answer.strip()[:300]}")
                for p in problems:
                    print(f"      ! {p}")
        watcher.cancel()

    free_mb = lowest_free[0] / 2**20
    print(f"\n{passed} of {len(cases)} answers correct")
    print(f"first token: mean {sum(firsts) / len(firsts):.0f} ms, max {max(firsts):.0f} ms; "
          f"total: mean {sum(totals) / len(totals):.0f} ms")  # fmt: skip
    print(f"lowest free RAM while answering: {free_mb:.0f} MB "
          f"({'OK' if free_mb >= 300 else 'BELOW the 300 MB gate'})")  # fmt: skip
    return 0 if passed == len(cases) and free_mb >= 300 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
