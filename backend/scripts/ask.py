"""Send sentences to the running backend and print the full trace. Run on the Pi from backend/:

    python scripts/ask.py "how much this month?"
    python scripts/ask.py "how much this month?" "what did I spend this month" ...
    python scripts/ask.py                       # interactive: one sentence per line

Uses the API on localhost (Uvicorn must be running), so it is exactly what the chat does.
Nothing is saved: writes stay as unconfirmed cards. Every command is also in
~/elsa-data/logs/commands.jsonl with the same trace.
"""

import json
import sys

import httpx

URL = "http://localhost:8000/api/command"


def show(text: str) -> None:
    resp = httpx.post(URL, json={"text": text}, timeout=60)
    if resp.status_code != 200:
        print(f"  HTTP {resp.status_code}: {resp.text}")
        return
    body = resp.json()
    t = body["trace"]
    print(f"\n> {text}")
    if t["guard"]:
        print(f"  guard      refused before Needle: {t['guard']}")
    else:
        conf = "-" if t["confidence"] is None else f"{t['confidence']:.2f}"
        print(f"  needle     confidence {conf}, {body['latency_ms']} ms")
        for c in t["needle_calls"] or [{"name": "(no call)", "arguments": {}}]:
            print(f"             {c['name']} {json.dumps(c['arguments'], ensure_ascii=False)}")
        if t["reasoning"]:
            print(f"  reasoning  {t['reasoning']}")
        if t["ungrounded"] or t["negation"]:
            print(f"  validation ungrounded={t['ungrounded']} negation={t['negation']}")
        p = t["policy"]
        print(f"  policy     refuse < {p['refuse_below']}, reads auto >= {p['read_auto_at']}, "
              f"notes auto >= {p['note_auto_at']}")  # fmt: skip
    for f in t["fixes"]:
        print(f"  fixed      {f['tool']}.{f['arg']}: {f['before']!r} -> {f['after']!r}")
    for d, item in zip(t["decisions"], body["items"], strict=False):
        args = json.dumps(d["args"], ensure_ascii=False) if d["args"] else ""
        print(f"  decision   {d['action']} {d['tool'] or ''} {args} ({d['reason']})")
        for w in d["warnings"]:
            print(f"             warning: {w}")
        shown = item.get("message") or item.get("question") or item.get("title") or ""
        print(f"  answer     [{item['type']}] {shown}")


def main() -> int:
    sentences = sys.argv[1:]
    if sentences:
        for s in sentences:
            show(s)
        return 0
    print("Type a sentence (empty line to stop).")
    while line := input("> ").strip():
        show(line)
    return 0


if __name__ == "__main__":
    sys.exit(main())
