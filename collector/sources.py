"""ニュース候補の収集（Google News RSS）。"""
from __future__ import annotations

import html
import re
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import feedparser
import httpx

GN_PARAMS = "hl=ja&gl=JP&ceid=JP:ja"
GN_SEARCH = "https://news.google.com/rss/search?q={q}+when:1d&" + GN_PARAMS
GN_SECTION = "https://news.google.com/rss/headlines/section/topic/{section}?" + GN_PARAMS
GN_TOP = "https://news.google.com/rss?" + GN_PARAMS

# 時事・ビジネス欄のプリセット名 → Google News のセクション
SECTIONS = {
    "トップ": None,
    "国内": "NATION",
    "国際": "WORLD",
    "ビジネス": "BUSINESS",
    "テクノロジー": "TECHNOLOGY",
    "科学": "SCIENCE",
    "健康": "HEALTH",
    "エンタメ": "ENTERTAINMENT",
    "スポーツ": "SPORTS",
}

USER_AGENT = "Mozilla/5.0 (compatible; jidai-sakiyomi/1.0)"
MAX_AGE = timedelta(hours=36)


def feed_url(topic: str) -> str:
    if topic in SECTIONS:
        section = SECTIONS[topic]
        return GN_SECTION.format(section=section) if section else GN_TOP
    return GN_SEARCH.format(q=quote_plus(topic))


def _strip_tags(s: str) -> str:
    return html.unescape(re.sub(r"<[^>]+>", " ", s or "")).strip()


def _split_source(title: str, source: str) -> str:
    suffix = f" - {source}"
    return title[: -len(suffix)] if source and title.endswith(suffix) else title


def normalize_title(title: str) -> str:
    t = unicodedata.normalize("NFKC", title).lower()
    return re.sub(r"[\s\W_]+", "", t)


def parse_feed(xml: str | bytes, now: datetime | None = None) -> list[dict]:
    now = now or datetime.now(timezone.utc)
    parsed = feedparser.parse(xml)
    items = []
    for e in parsed.entries:
        source = (e.get("source") or {}).get("title", "")
        title = _split_source(e.get("title", "").strip(), source)
        if not title:
            continue
        published = None
        if e.get("published_parsed"):
            published = datetime.fromtimestamp(time.mktime(e.published_parsed), timezone.utc)
            if now - published > MAX_AGE:
                continue
        snippet = _strip_tags(e.get("summary", ""))
        if normalize_title(snippet).startswith(normalize_title(title)):
            snippet = ""
        items.append({
            "title": title,
            "source": source,
            "url": e.get("link", ""),
            "published": published.isoformat() if published else None,
            "snippet": snippet[:300],
        })
    return items


def dedupe(items: list[dict], seen: set[str] | None = None) -> list[dict]:
    seen = seen if seen is not None else set()
    out = []
    for it in items:
        key = normalize_title(it["title"])[:40]
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def fetch_candidates(topic: str, limit: int = 25, seen: set[str] | None = None) -> list[dict]:
    resp = httpx.get(feed_url(topic), headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
    resp.raise_for_status()
    return dedupe(parse_feed(resp.content), seen)[:limit]
