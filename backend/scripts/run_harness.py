"""Score the real Needle on tests/command_set.yaml. Run on the Pi from backend/:

    python scripts/run_harness.py              # prints the table and the totals
    python scripts/run_harness.py --save       # also writes ~/elsa-data/logs/harness-*.json

Stop the backend first if RAM is tight: this loads its own copy of Needle.
"""

import json
import statistics
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.clean import for_needle  # noqa: E402
from app.ai.decision import Decision, Policy  # noqa: E402
from app.ai.guard import unsupported  # noqa: E402
from app.ai.harness import ASK, FAIL, PASS, score  # noqa: E402
from app.ai.needle_router import needle_loader  # noqa: E402
from app.ai.pipeline import after_needle  # noqa: E402
from app.ai.read_words import read_decisions  # noqa: E402
from app.ai.tools import to_elsa  # noqa: E402
from app.config import Settings  # noqa: E402
from app.storage.store import DataStore  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "tests" / "command_set.yaml"


def main() -> int:
    settings = Settings()
    settings.export_library_env()
    categories = DataStore(settings.app_data_dir).preferences()[0].expense_categories
    policy = Policy(settings.refuse_below, settings.read_auto_at, settings.note_auto_at)
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))

    t0 = time.monotonic()
    agent = needle_loader(categories)()
    print(f"Needle loaded in {time.monotonic() - t0:.1f} s; {len(cases)} commands\n")

    rows, latencies = [], []
    for case in cases:
        start = time.monotonic()
        text = for_needle(case["text"])  # same steps and order as Commands.handle
        blocked = unsupported(text)
        if blocked:
            response, decisions = {}, [Decision("refuse", None, {}, None, blocked)]
        elif quick := read_decisions(text, categories):
            response, decisions = {}, quick
        else:
            response = to_elsa(agent.complete(text))
            decisions, _ = after_needle(text, response, policy, categories)
        ms = (time.monotonic() - start) * 1000
        latencies.append(ms)
        result = score(case, decisions)
        conf = response.get("confidence")
        rows.append({**case, "grade": result.grade, "detail": result.detail,
                     "critical": result.critical, "confidence": conf, "ms": round(ms),
                     "calls": response.get("function_calls")})  # fmt: skip
        flag = " !" if result.critical else ""
        conf_text = f"{conf:.2f}" if isinstance(conf, int | float) else "  - "
        print(f"{result.grade:4} {conf_text} {ms:6.0f} ms  {case['text'][:52]:52}  "
              f"{result.detail}{flag}")  # fmt: skip

    counts = {g: sum(r["grade"] == g for r in rows) for g in (PASS, ASK, FAIL)}
    critical = sum(r["critical"] for r in rows)
    print(
        f"\nPASS {counts[PASS]}  ASK {counts[ASK]}  FAIL {counts[FAIL]}  "
        f"(critical {critical})  of {len(rows)}"
    )
    print(
        f"latency: mean {statistics.mean(latencies):.0f} ms, "
        f"median {statistics.median(latencies):.0f} ms, max {max(latencies):.0f} ms"
    )

    if "--save" in sys.argv:
        out = settings.app_data_dir / "logs" / f"harness-{datetime.now():%Y-%m-%d_%H%M}.json"
        out.parent.mkdir(parents=True, exist_ok=True)
        summary = {"counts": counts, "critical": critical,
                   "latency_ms": {"mean": statistics.mean(latencies),
                                  "median": statistics.median(latencies),
                                  "max": max(latencies)}}  # fmt: skip
        out.write_text(json.dumps({"summary": summary, "rows": rows}, indent=2, default=str))
        print(f"saved {out}")
    return 1 if critical else 0


if __name__ == "__main__":
    sys.exit(main())
