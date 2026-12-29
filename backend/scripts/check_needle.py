"""Phase 1 first task: does Needle install, load and route on this Pi?

Run on the Pi from backend/:  python scripts/check_needle.py
Nothing is written anywhere; the tool only echoes its arguments.
"""

import platform
import sys
import time

import psutil


def rss_mb() -> int:
    return psutil.Process().memory_info().rss // 2**20


def main() -> int:
    print(f"Python {platform.python_version()} on {platform.machine()} ({platform.system()})")
    print(f"RSS before import: {rss_mb()} MB")

    start = time.monotonic()
    try:
        import needle
    except ImportError as exc:
        print(f"FAIL: cannot import needle: {exc}")
        print("Install it with: pip install cactus-needle")
        return 1

    @needle.tool
    def log_expense(amount: float, category: str) -> dict:
        """Log money spent in a category."""
        return {"amount": amount, "category": category}

    agent = needle.Needle(tools=[log_expense])
    print(f"Loaded in {time.monotonic() - start:.1f} s, RSS now {rss_mb()} MB")

    for text in ["I spent 240 kr on groceries", "What is the capital of France?"]:
        agent.reset()
        t0 = time.monotonic()
        response = agent.run(text)
        print(f"\n> {text}\n  {time.monotonic() - t0:.2f} s -> {response}")

    print(f"\nPeak RSS about {rss_mb()} MB")
    print("OK: record the version with: pip show cactus-needle")
    return 0


if __name__ == "__main__":
    sys.exit(main())
