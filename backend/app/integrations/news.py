"""Headlines from the RSS feeds in preferences.md (BBC by default). Fetched by a scheduled job;
requests only read the cache. RSS descriptions are already one-line summaries, so no model
is needed for the digest."""

import json
import logging
import os
import xml.etree.ElementTree as ET
from datetime import datetime, timedelta
from email.utils import parsedate_to_datetime
from pathlib import Path

import httpx
from pydantic import BaseModel

from app.storage.models import NewsFeed

log = logging.getLogger(__name__)

PER_FEED = 4
MAX_ITEMS = 8
STALE_AFTER = timedelta(hours=3)


class NewsItem(BaseModel):
    title: str
    summary: str
    link: str
    source: str
    published: datetime | None = None


class News(BaseModel):
    fetched_at: datetime
    stale: bool = False
    items: list[NewsItem]
    errors: list[str] = []


def parse_rss(xml: bytes | str, source: str, limit: int = PER_FEED) -> list[NewsItem]:
    root = ET.fromstring(xml)
    items = []
    for it in root.iter("item"):
        title = (it.findtext("title") or "").strip()
        link = (it.findtext("link") or "").strip()
        if not title or not link.startswith(("https://", "http://")):
            continue
        try:
            published = parsedate_to_datetime(it.findtext("pubDate") or "")
        except (TypeError, ValueError):
            published = None
        summary = (it.findtext("description") or "").strip()
        items.append(NewsItem(title=title, summary=summary, link=link, source=source,
                              published=published))  # fmt: skip
        if len(items) >= limit:
            break
    return items


def merge(per_feed: list[list[NewsItem]], limit: int = MAX_ITEMS) -> list[NewsItem]:
    """Round-robin over the feeds in their preferences.md order, skipping repeated titles."""
    seen: set[str] = set()
    out: list[NewsItem] = []
    for rank in range(max((len(f) for f in per_feed), default=0)):
        for feed in per_feed:
            if rank < len(feed) and feed[rank].title.casefold() not in seen:
                seen.add(feed[rank].title.casefold())
                out.append(feed[rank])
    return out[:limit]


class NewsService:
    def __init__(self, client: httpx.AsyncClient, cache_file: Path, timeout_s: float = 10.0):
        self.client = client
        self.cache_file = cache_file
        self.timeout_s = timeout_s
        self.last_error: str | None = None

    async def refresh(self, feeds: list[NewsFeed], now: datetime) -> bool:
        """Fetch every feed. A feed that fails is skipped; if all fail the cache is kept."""
        per_feed, errors = [], []
        for feed in feeds:
            try:
                resp = await self.client.get(
                    feed.url, timeout=self.timeout_s, follow_redirects=True
                )
                resp.raise_for_status()
                per_feed.append(parse_rss(resp.content, feed.name))
            except (httpx.HTTPError, ET.ParseError, ValueError) as exc:
                errors.append(f"{feed.name}: {type(exc).__name__}")
        items = merge(per_feed)
        if not items:
            self.last_error = "; ".join(errors) or "no feeds in preferences.md"
            log.warning("News refresh failed, keeping cache: %s", self.last_error)
            return False
        self._write(News(fetched_at=now, items=items, errors=errors))
        self.last_error = None
        return True

    def _write(self, news: News) -> None:
        self.cache_file.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.cache_file.with_suffix(".tmp")
        tmp.write_text(news.model_dump_json(indent=2), encoding="utf-8")
        os.replace(tmp, self.cache_file)

    def cached(self, now: datetime) -> News | None:
        try:
            news = News.model_validate(json.loads(self.cache_file.read_text("utf-8")))
        except (OSError, ValueError) as exc:
            if not isinstance(exc, FileNotFoundError):
                log.warning("News cache unreadable: %s", exc)
            return None
        news.stale = now - news.fetched_at > STALE_AFTER
        return news
