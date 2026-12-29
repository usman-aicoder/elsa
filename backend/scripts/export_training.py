"""Turn the examples Elsa kept (<data>/training/examples.jsonl) into two training files, for
fine-tuning a local model later (a LoRA for Qwen). Nothing is sent anywhere. Run on the Pi from
backend/:

    python scripts/export_training.py

Writes <data>/training/export-<date>/routes.jsonl (a sentence -> the calls chosen for it) and
answers.jsonl (the messages a model saw -> its answer), each line labelled "good", "bad" or
"unrated" (app.services.training.TrainingSet.export).
"""

import json
import sys
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.config import Settings  # noqa: E402
from app.services.training import TrainingSet  # noqa: E402


def main() -> None:
    folder = Settings().app_data_dir / "training"
    kept = TrainingSet(folder / "examples.jsonl", datetime.now)
    routes, answers = kept.export()
    out = folder / f"export-{datetime.now():%Y-%m-%d}"
    out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("routes.jsonl", routes), ("answers.jsonl", answers)):
        lines = [json.dumps(r, ensure_ascii=False, default=str) for r in rows]
        (out / name).write_text("".join(line + "\n" for line in lines), encoding="utf-8")
        labels = {k: sum(1 for r in rows if r["label"] == k) for k in ("good", "bad", "unrated")}
        print(f"{name}: {len(rows)} ({labels})")
    print(f"Written to {out}")


if __name__ == "__main__":
    main()
