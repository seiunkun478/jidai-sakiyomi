import json
from datetime import datetime, timezone

from collector import analyze, sources
from collector.llm import parse_json

NOW = datetime(2026, 12, 14, 3, 0, tzinfo=timezone.utc)
RSS = """<?xml version="1.0" encoding="UTF-8"?><rss version="2.0"><channel>
<item><title>日銀が利上げを決定 - 日経新聞</title><link>https://example.com/a</link>
<pubDate>Mon, 14 Dec 2026 01:00:00 GMT</pubDate><description>&lt;a href="x"&gt;日銀が利上げを決定&lt;/a&gt;</description>
<source url="https://nikkei.com">日経新聞</source></item>
<item><title>日銀が利上げを決定 - 朝日新聞</title><link>https://example.com/b</link>
<pubDate>Mon, 14 Dec 2026 02:00:00 GMT</pubDate><source url="https://asahi.com">朝日新聞</source></item>
<item><title>古いニュース - 毎日新聞</title><link>https://example.com/c</link>
<pubDate>Wed, 09 Dec 2026 02:00:00 GMT</pubDate><source url="https://mainichi.jp">毎日新聞</source></item>
</channel></rss>"""


def test_parse_feed_strips_source_and_old_items():
    items = sources.parse_feed(RSS, now=NOW)
    assert [i["title"] for i in items] == ["日銀が利上げを決定", "日銀が利上げを決定"]
    assert items[0]["source"] == "日経新聞"
    assert items[0]["snippet"] == ""


def test_dedupe_across_topics():
    seen: set[str] = set()
    items = sources.parse_feed(RSS, now=NOW)
    assert len(sources.dedupe(items, seen)) == 1
    assert sources.dedupe(items, seen) == []


def test_feed_url_sections_and_search():
    assert "topic/BUSINESS" in sources.feed_url("ビジネス")
    assert sources.feed_url("トップ").startswith("https://news.google.com/rss?")
    assert "search?q=%E6%A0%B8%E8%9E%8D%E5%90%88" in sources.feed_url("核融合")


def test_parse_json_variants():
    assert parse_json('{"a": 1}') == {"a": 1}
    assert parse_json('```json\n{"a": 1}\n```') == {"a": 1}
    assert parse_json('はい。{"a": 1} 以上') == {"a": 1}


class FakeLLM:
    is_mock = False

    def __init__(self, payload):
        self.payload = payload

    def generate_json(self, system, user):
        return self.payload


def test_analyze_topic_maps_sources_and_normalizes():
    cands = sources.parse_feed(RSS, now=NOW)
    llm = FakeLLM({"items": [
        {"label": "謎ラベル", "headline": "低", "importance": 1, "sources": [1, 99]},
        {"label": "政策", "headline": "高", "importance": "5", "sources": [0]},
        {"label": "政策", "headline": "", "sources": [0]},
    ]})
    items = analyze.analyze_topic(llm, "時事", "国内", cands, 3)
    assert [i["headline"] for i in items] == ["高", "低"]
    assert items[0]["importance"] == 3
    assert items[1]["label"] == "社会・暮らし"
    assert items[1]["sources"] == [{"title": "日銀が利上げを決定", "source": "朝日新聞", "url": "https://example.com/b"}]


def test_update_index(tmp_path):
    from collector.main import update_index
    for d in ("2026-12-13", "2026-12-14"):
        (tmp_path / f"{d}.json").write_text(json.dumps({"date": d, "outlook": {"tldr": [d]}}))
    assert [e["date"] for e in update_index(tmp_path)] == ["2026-12-14", "2026-12-13"]
