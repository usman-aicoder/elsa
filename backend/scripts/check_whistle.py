"""Voice step 0 (VOICE.md §6): does Whistle load and run fast enough on this Pi, next to Needle?

    cd ~/elsa/backend && source ~/elsa-env/bin/activate
    HF_HUB_OFFLINE=0 python scripts/check_whistle.py --download   # once: fetch whistle.cact
    python scripts/check_whistle.py                               # timing, memory, Needle too
    python scripts/check_whistle.py --clips ~/clips               # plus your own recordings

Clips are 16 kHz mono 16-bit WAV files. Put the sentence you said in a .txt file with the
same name (call-sara.wav + call-sara.txt) to have the words compared. The keyword hints come
from ~/elsa-data, as in the app. Nothing is written anywhere.
"""

import argparse
import array
import math
import sys
import time
from pathlib import Path

import psutil

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from app.ai.needle_router import needle_loader  # noqa: E402
from app.ai.speech import LANGUAGE, BadAudio, read_wav  # noqa: E402
from app.ai.spoken import tidy  # noqa: E402
from app.api.voice import voice_keywords  # noqa: E402
from app.config import Settings  # noqa: E402
from app.storage.store import DataStore  # noqa: E402


def rss_mb() -> int:
    return psutil.Process().memory_info().rss // 2**20


def word_errors(heard: str, expected: str) -> int:
    """Words to add, drop or change to get from heard to expected (case and . , ? ignored)."""
    a = [w.strip(".,?!").lower() for w in heard.split()]
    b = [w.strip(".,?!").lower() for w in expected.split()]
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        prev, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            prev, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, prev + (x != y))
    return row[-1]


def synthetic(seconds: float, tone: bool) -> array.array:
    n = int(seconds * 16_000)
    return array.array("f", [0.2 * math.sin(i / 8) if tone else 0.0 for i in range(n)])


def timed(model, samples, keywords) -> tuple[dict, float]:
    start = time.monotonic()
    result = model.transcribe(samples, language=LANGUAGE, keywords=keywords or None)
    return result, time.monotonic() - start


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--clips", type=Path, help="a folder of WAV clips (and .txt sentences)")
    parser.add_argument("--download", action="store_true", help="fetch whistle.cact and stop")
    args = parser.parse_args()

    settings = Settings()
    if not args.download:
        settings.export_library_env()  # offline and no telemetry, as in the app
    print(f"RSS before import: {rss_mb()} MB")
    try:
        import needle
    except ImportError as exc:
        print(f"FAIL: cannot import needle: {exc}")
        return 1

    if args.download:
        from needle.agent import fetch

        print(f"Downloaded to {fetch.fetch_weights(fetch.WHISTLE)}")
        return 0

    start = time.monotonic()
    try:
        whistle = needle.Whistle()
    except Exception as exc:
        print(f"FAIL: Whistle did not load: {type(exc).__name__}: {exc}")
        print("Download it once with: HF_HUB_OFFLINE=0 python scripts/check_whistle.py --download")
        return 1
    print(f"Whistle loaded in {time.monotonic() - start:.2f} s, RSS now {rss_mb()} MB")

    store = DataStore(settings.app_data_dir)
    keywords = voice_keywords(store)
    print(f"Keyword hints from {settings.app_data_dir}: {len(keywords)}")

    print("\nSynthetic clips (no speech; should come back empty or nearly so):")
    for label, seconds, tone in [("silence 2 s", 2, False), ("tone 5 s", 5, True)]:
        result, took = timed(whistle, synthetic(seconds, tone), keywords)
        print(f"  {label:12} {took:5.2f} s  -> {result.get('text', '')!r}")

    start = time.monotonic()
    categories = store.preferences()[0].expense_categories
    agent = needle_loader(categories)()
    print(f"\nNeedle loaded after Whistle in {time.monotonic() - start:.2f} s, RSS {rss_mb()} MB")
    text = "Remind me tomorrow at 9 to call the dentist"
    start = time.monotonic()
    calls = agent.complete(text).get("function_calls")
    print(f"  Needle: {text!r} -> {calls} ({time.monotonic() - start:.2f} s)")
    result, took = timed(whistle, synthetic(2, False), keywords)
    print(f"  Whistle again after Needle: OK ({took:.2f} s)")

    if args.clips:
        clips = sorted(args.clips.expanduser().glob("*.wav"))
        print(f"\nYour clips ({len(clips)}): with hints | without hints")
        total_words = total_errors = 0
        for clip in clips:
            try:
                samples, seconds = read_wav(clip.read_bytes())
            except BadAudio as exc:
                print(f"  {clip.name}: skipped ({exc})")
                continue
            with_hints, took = timed(whistle, samples, keywords)
            without, took_plain = timed(whistle, samples, [])
            expected_file = clip.with_suffix(".txt")
            line = f"  {clip.name} ({seconds:.1f} s) {took:.2f} s | {took_plain:.2f} s"
            typed = tidy(with_hints.get("text", ""))  # what the Ask box gets
            print(line)
            print(f"    Whistle:  {with_hints.get('text', '')!r}")
            print(f"    typed:    {typed!r}")
            print(f"    no hints: {without.get('text', '')!r}")
            if expected_file.exists():
                expected = expected_file.read_text("utf-8-sig").strip()  # a BOM from Windows tools
                errors = word_errors(typed, expected)
                total_words += len(expected.split())
                total_errors += errors
                print(f"    said:     {expected!r}  -> {errors} word(s) wrong")
        if total_words:
            print(f"\nWord error rate of the typed text: {100 * total_errors / total_words:.1f} %")

    print(f"\nPeak RSS about {rss_mb()} MB. Version: pip show cactus-needle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
