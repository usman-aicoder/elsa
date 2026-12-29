"""Check the Perplexity key and model from the Pi, and show why a request fails.

    cd ~/elsa/backend && source ~/elsa-env/bin/activate
    python scripts/check_perplexity.py            # the key saved on the Settings page
    python scripts/check_perplexity.py --model sonar-pro

Sends a few tiny requests (a fraction of a cent each) and prints the status and Perplexity's
own error message for each. The key is read from ~/elsa-data/secrets.json and is never
printed; only its last 4 characters are shown.
"""

import argparse
import json
import sys
from pathlib import Path

import httpx

URL = "https://api.perplexity.ai/chat/completions"


def load_key(data_dir: Path) -> str:
    try:
        key = json.loads((data_dir / "secrets.json").read_text("utf-8")).get("perplexity_api_key")
    except (OSError, ValueError) as exc:
        sys.exit(f"Could not read {data_dir / 'secrets.json'}: {exc}")
    if not key:
        sys.exit("No Perplexity key saved yet: add it on the Settings page.")
    return key


def reason(resp: httpx.Response, key: str) -> str:
    try:
        body = resp.json()
        err = body.get("error", body.get("detail", body))
        text = err.get("message", json.dumps(err)) if isinstance(err, dict) else str(err)
    except ValueError:
        text = resp.text
    return text.replace(key, "<key>")[:400]  # never echo the key back


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data-dir", type=Path, default=Path.home() / "elsa-data")
    parser.add_argument("--model", default="sonar", help="the model Elsa uses (default sonar)")
    args = parser.parse_args()

    key = load_key(args.data_dir)
    pplx = key.startswith("pplx-")
    print(f"Key: ...{key[-4:]}  ({len(key)} characters, starts with 'pplx-': {pplx})")
    if key != key.strip() or any(c.isspace() for c in key):
        print("  Warning: the key contains spaces or line breaks.")

    tries = [
        (
            "Old key test (max_tokens 1)",
            args.model,
            [{"role": "user", "content": "Say OK."}],
            1,
        ),
        ("Key test (max_tokens 20)", args.model, [{"role": "user", "content": "Say OK."}], 20),
        (
            "Elsa's web search",
            args.model,
            [
                {"role": "system", "content": "Answer briefly and factually in a few sentences."},
                {"role": "user", "content": "What is the capital of Sweden?"},
            ],
            100,
        ),
    ]
    if args.model != "sonar-pro":
        tries.append(("Another model: sonar-pro", "sonar-pro", tries[1][2], 20))

    with httpx.Client(timeout=httpx.Timeout(30, connect=5)) as client:
        for label, model, messages, max_tokens in tries:
            try:
                resp = client.post(
                    URL,
                    headers={"Authorization": f"Bearer {key}"},
                    json={"model": model, "messages": messages, "max_tokens": max_tokens},
                )
            except httpx.HTTPError as exc:
                print(f"\n{label} [{model}]: no answer ({type(exc).__name__}). Is the Pi online?")
                continue
            print(f"\n{label} [{model}]: HTTP {resp.status_code}")
            if resp.status_code == 200:
                data = resp.json()
                answer = data["choices"][0]["message"]["content"].strip()
                print(f"  OK. Model used: {data.get('model')}. Answer: {answer[:150]!r}")
            else:
                print(f"  Perplexity says: {reason(resp, key)}")


if __name__ == "__main__":
    main()
