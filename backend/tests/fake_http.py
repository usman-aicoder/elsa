"""One fake for every outside service: Ollama, Perplexity, the RSS feeds. Each can be
switched to down / erroring per test, and every request is recorded."""

import json

import httpx

from tests.conftest import MODEL

RSS = """<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0"><channel><title>BBC</title>
<item><title>{a}</title><description>Summary of {a}.</description>
<link>https://www.bbc.co.uk/news/{a_id}</link>
<pubDate>Fri, 30 Oct 2026 06:00:00 GMT</pubDate></item>
<item><title>{b}</title><description>Summary of {b}.</description>
<link>https://www.bbc.co.uk/news/{b_id}</link>
<pubDate>Fri, 30 Oct 2026 05:00:00 GMT</pubDate></item>
<item><title>No link</title><description>Dropped.</description></item>
</channel></rss>"""


def rss(a: str, b: str) -> str:
    return RSS.format(a=a, b=b, a_id=a.replace(" ", "-"), b_id=b.replace(" ", "-"))


class FakeWorld:
    def __init__(self):
        self.ollama = "up"  # up | down | missing
        self.answer = ["You spent ", "2544.80 SEK", " this month."]
        self.answers: list[str] = []
        self.perplexity = "ok"  # ok | bad_key | offline | rate_limited | bad_request
        self.feeds_down = False
        self.requests: list[httpx.Request] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request)
        url = str(request.url)
        if "11434" in url:
            return self._ollama(request)
        if "perplexity.ai" in url:
            return self._perplexity(request)
        if "bbci.co.uk" in url:
            if self.feeds_down:
                raise httpx.ConnectError("no internet", request=request)
            name = url.rsplit("/", 2)[-2]
            return httpx.Response(200, text=rss(f"{name} story one", f"{name} story two"))
        return httpx.Response(404)

    def _ollama(self, request: httpx.Request) -> httpx.Response:
        if self.ollama == "down":
            raise httpx.ConnectError("connection refused", request=request)
        if request.url.path == "/api/tags":
            return httpx.Response(200, json={"models": [{"name": MODEL}]})
        if self.ollama == "missing":
            return httpx.Response(404, json={"error": f"model '{MODEL}' not found"})
        # self.answers: one answer per call, in order (the briefing asks in parts)
        answer = [self.answers.pop(0)] if self.answers else self.answer
        lines = [json.dumps({"message": {"content": p}, "done": False}) for p in answer]
        lines.append(json.dumps({"message": {"content": ""}, "done": True}))
        return httpx.Response(200, text="\n".join(lines) + "\n")

    def _perplexity(self, request: httpx.Request) -> httpx.Response:
        if self.perplexity == "offline":
            raise httpx.ConnectError("no internet", request=request)
        if self.perplexity == "bad_key":
            return httpx.Response(401, json={"error": "invalid key"})
        if self.perplexity == "rate_limited":
            return httpx.Response(429)
        if self.perplexity == "bad_request":  # echoes the key, as an error page might
            key = request.headers["authorization"].removeprefix("Bearer ")
            message = f"Invalid model 'sonar-x'. Permitted models: sonar, sonar-pro. ({key})"
            return httpx.Response(
                400, json={"error": {"message": message, "type": "invalid_model"}}
            )
        return httpx.Response(
            200,
            json={
                "choices": [{"message": {"content": "Open 10-19 on weekdays."}}],
                "search_results": [
                    {"title": "Systembolaget Odenplan", "url": "https://www.systembolaget.se/x"},
                    {"title": "Bad", "url": "javascript:alert(1)"},
                ],
            },
        )

    def last_json(self, host_part: str) -> dict:
        req = [r for r in self.requests if host_part in str(r.url)][-1]
        return json.loads(req.content)
