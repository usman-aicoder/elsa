"""Compare tool-schema styles on the real Needle. Run on the Pi from backend/, Uvicorn stopped:

    python scripts/probe_needle.py            # ~7 minutes: 4 variants x 37 commands

Each variant is one combination of tool schemas (Elsa's or Needle-style, see app.ai.tools)
and system prompt. Every response is scored at several refuse_below thresholds, so one run
shows both which wording Needle understands best and where the threshold should sit.
Raw responses go to ~/elsa-data/logs/probe-*.json.
"""

import json
import sys
import time
from datetime import datetime
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import needle  # noqa: E402

from app.ai.decision import Policy, decide  # noqa: E402
from app.ai.harness import ASK, FAIL, PASS, score  # noqa: E402
from app.ai.tools import (  # noqa: E402
    NEEDLE_SYSTEM,
    SYSTEM,
    build_needle_style_tools,
    build_tools,
    to_elsa,
)
from app.config import Settings  # noqa: E402
from app.storage.store import DataStore  # noqa: E402

CASES = Path(__file__).resolve().parents[1] / "tests" / "command_set.yaml"
THRESHOLDS = (0.3, 0.2, 0.1, 0.0)

VARIANTS = {
    "A elsa+ours": (build_tools, SYSTEM),
    "B elsa+needle": (build_tools, NEEDLE_SYSTEM),
    "C needle+needle": (build_needle_style_tools, NEEDLE_SYSTEM),
    "D needle+ours": (build_needle_style_tools, SYSTEM),
}


def main() -> int:
    settings = Settings()
    settings.export_library_env()
    categories = DataStore(settings.app_data_dir).preferences()[0].expense_categories
    cases = yaml.safe_load(CASES.read_text(encoding="utf-8"))

    raw: dict[str, list[dict]] = {}
    for label, (tools, system) in VARIANTS.items():
        agent = needle.Needle(
            tools=tools(categories), system=system, stateless=True, auto_date=False
        )
        start = time.monotonic()
        raw[label] = [to_elsa(agent.complete(c["text"])) for c in cases]
        print(f"{label:18} done in {time.monotonic() - start:5.0f} s", flush=True)
        if hasattr(agent, "close"):
            agent.close()

    grades: dict[tuple[str, float], list] = {}
    for label, responses in raw.items():
        for t in THRESHOLDS:
            policy = Policy(t, max(t, settings.read_auto_at), settings.note_auto_at)
            grades[label, t] = [
                score(c, decide(r, policy)) for c, r in zip(cases, responses, strict=True)
            ]

    print("\nPer command at refuse_below 0.3 (grade letter + confidence):")
    print(f"{'':44}" + "".join(f"{label[:1]:>8}" for label in raw))
    for i, case in enumerate(cases):
        cells = ""
        for label, responses in raw.items():
            conf = responses[i].get("confidence")
            conf_text = f"{conf:.2f}" if isinstance(conf, int | float) else " -  "
            cells += f"  {grades[label, 0.3][i].grade[0]} {conf_text}"
        print(f"{case['text'][:44]:44}{cells}")

    print("\nTotals (PASS / ASK / FAIL, critical) by refuse_below:")
    print(f"{'':18}" + "".join(f"{t:>20}" for t in THRESHOLDS))
    for label in raw:
        row = ""
        for t in THRESHOLDS:
            g = [s.grade for s in grades[label, t]]
            crit = sum(s.critical for s in grades[label, t])
            row += f"{g.count(PASS):>8} /{g.count(ASK):>2} /{g.count(FAIL):>2}, {crit}"
        print(f"{label:18}{row}")

    out = settings.app_data_dir / "logs" / f"probe-{datetime.now():%Y-%m-%d_%H%M}.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    rows = [{"text": c["text"], **{label: raw[label][i] for label in raw}}
            for i, c in enumerate(cases)]  # fmt: skip
    out.write_text(json.dumps(rows, indent=2, default=str))
    print(f"\nsaved {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
