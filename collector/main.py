"""毎朝の収集→解説→保存のエントリポイント。 python -m collector.main"""
from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from collector import analyze, sources
from collector.llm import LLM

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "config" / "topics.json"
SOURCES = ROOT / "config" / "sources.json"
DATA_DIR = ROOT / "site" / "data"
JST = timezone(timedelta(hours=9))
SECTION_NAMES = {"interests": "自分の興味", "general": "時事・ビジネス"}


def log(msg: str) -> None:
    print(msg, file=sys.stderr, flush=True)


def load_config(path: Path = CONFIG) -> dict:
    cfg = json.loads(path.read_text(encoding="utf-8"))
    cfg.setdefault("interests", [])
    cfg.setdefault("general", [])
    cfg["items_per_topic"] = max(1, min(10, int(cfg.get("items_per_topic", 3))))
    return cfg


def load_previous(date: str) -> dict | None:
    for f in sorted(DATA_DIR.glob("20*.json"), reverse=True):
        if f.stem < date:
            return json.loads(f.read_text(encoding="utf-8")).get("outlook")
    return None


def build_digest(cfg: dict, llm: LLM, date: str, policy: dict) -> dict:
    seen: set[str] = set()
    sections: dict[str, list] = {}
    errors = []
    try:
        queries = analyze.search_queries(llm, [t for t in cfg["interests"] + cfg["general"] if t not in sources.SECTIONS])
    except Exception as e:
        log(f"検索キーワード作成に失敗（テーマ名のまま検索）: {e}")
        queries = {}
    for key in ("interests", "general"):
        sections[key] = []
        for topic in cfg[key]:
            log(f"[{SECTION_NAMES[key]}] {topic}")
            try:
                q = queries.get(topic, {})
                cands = sources.fetch_candidates(topic, policy, q.get("en"), q.get("ja"), seen=seen)
                log(f"  候補: 国内{sum(c['lang'] == 'ja' for c in cands)}件 / 海外{sum(c['lang'] == 'en' for c in cands)}件")
                items = analyze.analyze_topic(llm, SECTION_NAMES[key], topic, cands, cfg["items_per_topic"])
            except Exception as e:  # 1テーマの失敗で全体を止めない
                log(f"  失敗: {e}")
                errors.append(f"{topic}: {e}")
                items = []
            sections[key].append({"topic": topic, "items": items})
    try:
        world = analyze.outlook(llm, sections, cfg["interests"], load_previous(date))
    except Exception as e:
        log(f"世界情勢の考察に失敗: {e}")
        errors.append(f"世界情勢: {e}")
        world = None
    return {
        "date": date,
        "generated_at": datetime.now(JST).isoformat(timespec="minutes"),
        "model": f"{llm.provider}/{llm.model}",
        "sections": sections,
        "outlook": world,
        "errors": errors,
    }


def update_index(data_dir: Path = DATA_DIR) -> list[dict]:
    entries = []
    for f in sorted(data_dir.glob("20*.json"), reverse=True):
        d = json.loads(f.read_text(encoding="utf-8"))
        entries.append({"date": d["date"], "tldr": (d.get("outlook") or {}).get("tldr", [])})
    (data_dir / "index.json").write_text(json.dumps(entries, ensure_ascii=False, indent=1), encoding="utf-8")
    return entries


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--date", default=datetime.now(JST).strftime("%Y-%m-%d"))
    p.add_argument("--provider", help="gemini / openai / anthropic / mock（省略時はAPIキーから自動判定）")
    args = p.parse_args(argv)

    llm = LLM(provider=args.provider)
    log(f"LLM: {llm.provider}/{llm.model}")
    policy = json.loads(SOURCES.read_text(encoding="utf-8"))
    digest = build_digest(load_config(), llm, args.date, policy)
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    (DATA_DIR / f"{args.date}.json").write_text(json.dumps(digest, ensure_ascii=False, indent=1), encoding="utf-8")
    update_index()
    total = sum(len(t["items"]) for ts in digest["sections"].values() for t in ts)
    log(f"完了: {total}件 / エラー{len(digest['errors'])}件")
    return 0 if total else 1


if __name__ == "__main__":
    sys.exit(main())
