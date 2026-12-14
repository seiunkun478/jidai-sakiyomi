"""ニュース候補の収集（Google News RSS）。"""
from __future__ import annotations

import html
import re
import sys
import time
import unicodedata
from datetime import datetime, timedelta, timezone
from urllib.parse import quote_plus

import feedparser
import httpx

EDITIONS = {"ja": "hl=ja&gl=JP&ceid=JP:ja", "en": "hl=en-US&gl=US&ceid=US:en"}
GN_SEARCH = "https://news.google.com/rss/search?q={q}+when:1d&{params}"
GN_SECTION = "https://news.google.com/rss/headlines/section/topic/{section}?{params}"
GN_TOP = "https://news.google.com/rss?{params}"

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

# 海外版で「国内」は日本関連のニュースを検索する
EN_SECTION_QUERY = {"国内": "Japan"}

USER_AGENT = "Mozilla/5.0 (compatible; jidai-sakiyomi/1.0)"
MAX_AGE = timedelta(hours=36)


def feed_url(query: str, lang: str = "ja", section: bool = False) -> str:
    params = EDITIONS[lang]
    if section:
        code = SECTIONS[query]
        return GN_SECTION.format(section=code, params=params) if code else GN_TOP.format(params=params)
    return GN_SEARCH.format(q=quote_plus(query), params=params)


def domain_of(url: str) -> str:
    host = re.sub(r"^https?://", "", url or "").split("/")[0].lower()
    return host[4:] if host.startswith("www.") else host


def _matches(domain: str, entry: str) -> bool:
    entry = entry.lower()
    if entry.startswith("."):
        return domain.endswith(entry)
    return domain == entry or domain.endswith("." + entry)


def classify(domain: str, policy: dict) -> str | None:
    """信頼度ランク（S/A）を返す。ブロック対象・リスト外は None（収集しない）。"""
    if not domain or any(_matches(domain, d) for d in policy.get("blocked", [])):
        return None
    for tier in ("S", "A"):
        if any(_matches(domain, d) for d in policy.get("tiers", {}).get(tier, {}).get("domains", [])):
            return tier
    return None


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
        src = e.get("source") or {}
        source = src.get("title", "")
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
            "domain": domain_of(src.get("href", "")),
            "url": e.get("link", ""),
            "published": published.isoformat() if published else None,
            "snippet": snippet[:300],
        })
    return items


def dedupe(items: list[dict], seen: set[str] | None = None, limit: int | None = None) -> list[dict]:
    seen = seen if seen is not None else set()
    out = []
    for it in items:
        if limit is not None and len(out) >= limit:
            break
        key = normalize_title(it["title"])[:40]
        if key in seen:
            continue
        seen.add(key)
        out.append(it)
    return out


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def _get(url: str, retries: int = 3) -> list[dict]:
    for attempt in range(retries + 1):
        resp = httpx.get(url, headers={"User-Agent": USER_AGENT}, timeout=30, follow_redirects=True)
        if resp.status_code != 429 or attempt == retries:
            break
        time.sleep(10 * (attempt + 1))
    resp.raise_for_status()
    return parse_feed(resp.content)


def filter_trusted(items: list[dict], policy: dict, per_domain: int = 4) -> list[dict]:
    """信頼できる媒体だけを残し、S→Aの順、同一媒体は最大 per_domain 件に絞る。"""
    counts: dict[str, int] = {}
    out = []
    for it in items:
        tier = classify(it.get("domain", ""), policy)
        if not tier or counts.get(it["domain"], 0) >= per_domain:
            continue
        counts[it["domain"]] = counts.get(it["domain"], 0) + 1
        out.append({**it, "tier": tier})
    return sorted(out, key=lambda it: it["tier"] != "S")


def en_urls(topic: str, query_en: str, policy: dict, group: int = 8) -> list[str]:
    """海外ニュースの取得URL。主要媒体は site: 指定（8媒体ずつ）で確実に拾い、加えて通常検索も行う。"""
    if topic in SECTIONS and topic not in EN_SECTION_QUERY:
        return [feed_url(topic, "en", section=True)]
    q = EN_SECTION_QUERY.get(topic, query_en)
    sites = policy.get("global_search_sites", [])
    urls = [
        feed_url(f"{q} ({' OR '.join('site:' + s for s in sites[i:i + group])})", "en")
        for i in range(0, len(sites), group)
    ]
    return urls + [feed_url(q, "en")]


def fetch_candidates(topic: str, policy: dict, query_en: str | None = None, query_ja: str | None = None,
                     limit: int = 20, seen: set[str] | None = None) -> list[dict]:
    """国内（日本語）と海外（英語）の両方から、信頼できる媒体の記事候補を集める。"""
    seen = seen if seen is not None else set()
    is_section = topic in SECTIONS
    ja = filter_trusted(_get(feed_url(topic if is_section else query_ja or topic, "ja", section=is_section)), policy)
    en_raw: list[dict] = []
    for url in en_urls(topic, query_en or topic, policy):
        try:
            en_raw += _get(url)
        except httpx.HTTPError as e:
            log(f"  海外検索の一部に失敗: {e}")
        time.sleep(1)
    en = filter_trusted(dedupe([it for it in en_raw if classify(it.get("domain", ""), policy)]), policy)
    for it in en:
        it["lang"] = "en"
    for it in ja:
        it["lang"] = "ja"
    return dedupe(ja, seen, limit) + dedupe(en, seen, limit)
