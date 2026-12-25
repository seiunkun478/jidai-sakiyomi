"""LLMによる選別・解説・世界情勢の考察。"""
from __future__ import annotations

import json

from collector.llm import LLM

LABELS = [
    "新技術", "新製品", "研究成果", "資金調達", "決算・業績", "M&A・提携", "市場動向",
    "規制・法律", "政策", "選挙・政治", "国際情勢", "紛争・安全保障", "事件・事故",
    "災害・気候", "社会・暮らし", "文化・エンタメ", "人事", "訴訟",
]

SYSTEM_ITEMS = f"""あなたは、新聞もテレビもSNSも見ない読者のための専属ニュース解説者です。
読者は毎朝このまとめだけで世の中の流れを掴みたいと考えています。
与えられたニュース候補から重要なものを選び、背景と「なぜ今話題なのか」まで日本語でわかりやすく解説してください。
候補には国内（日本語）と海外（英語）の記事が含まれます。日本の報道だけに偏らず、世界的に重要な動きも積極的に選んでください。
英語の記事も含め、出力はすべて自然な日本語にしてください（固有名詞は必要に応じて英語を併記）。
各候補には媒体の信頼度ランク（S=通信社・主要紙・公的機関 / A=専門メディア等）が付いています。
同じ出来事ならSランクの情報を優先して事実を書き、Aランクのみの情報は慎重に扱ってください。

ルール:
- 同じ出来事を報じた複数の候補は1件にまとめ、sources に全て含める
- 単なる宣伝・イベント告知・地域の小ネタより、社会やビジネスへの影響が大きいものを優先
- label は次から1つだけ選ぶ: {" / ".join(LABELS)}
- tag は内容を一言で表す短いキーワード（例: "#半導体輸出規制"）
- headline は専門用語を避けた30字以内の見出し。one_liner は「要するに何が起きたか」を50字以内で
- importance は 3=必読 / 2=知っておくと良い / 1=余裕があれば
- background は、この出来事に至るまでの経緯や前提知識を、知らない人向けに説明する
- why_trending は、なぜ「今」ニュースになっているのか（きっかけ・タイミング・注目される理由）
- story は、ビジネス・法律・経済・政策など抽象的で難しい話題のとき、架空の人物や会社を使った具体的なストーリーで
  「例えば〇〇さんの場合…」のように身近に感じられる例え話を書く。平易な話題なら空文字でよい
- so_what は、読者にとって何が変わるか・今後どこに注目すべきか
- 候補にない事実は創作しない。不確かなことは「〜とみられる」など推測と分かる表現にする

出力形式(JSON):
{{"items": [{{"label": "", "tag": "", "headline": "", "one_liner": "", "importance": 2,
  "summary": "2〜3文の要約", "background": "", "why_trending": "", "story": "", "so_what": "",
  "sources": [候補番号の整数]}}]}}"""

SYSTEM_OUTLOOK = """あなたは地政学・経済・テクノロジーに精通した未来洞察のアナリストです。
今朝集めたニュース全体を俯瞰し、「時代がどう動いているか」「今後どうなっていくか」を日本語で考察してください。
個々のニュースの言い換えではなく、複数のニュースをつなぐ構造的な流れ（潮流）を見つけることが重要です。
予測には根拠と確度を添え、断定しすぎないこと。前日の考察が与えられた場合は、そこからの変化にも触れてください。

出力形式(JSON):
{"tldr": ["今朝これだけ知っておけばOKという要点を3つ。各40字以内"],
 "big_picture": "いま世界で起きている大きな変化を3〜5文で",
 "currents": [{"title": "潮流の名前（15字以内）", "description": "何が起きていて、なぜそうなっているか",
               "evidence": ["根拠となる今朝のニュース見出し"]}],
 "forecasts": [{"horizon": "3ヶ月", "prediction": "", "confidence": "高|中|低"},
               {"horizon": "1年", "prediction": "", "confidence": ""},
               {"horizon": "5年", "prediction": "", "confidence": ""}],
 "watch_points": ["今後注目すべき出来事・指標・日程"],
 "for_you": "読者の興味領域（与えられる）に引きつけて、何を意識・準備しておくと良いか"}"""


def _candidates_text(candidates: list[dict]) -> str:
    lines = []
    for i, c in enumerate(candidates):
        region = "海外" if c.get("lang") == "en" else "国内"
        line = f"[{i}] [{region}/信頼度{c.get('tier', '-')}] {c['title']}（{c['source']}）"
        if c.get("snippet"):
            line += f"\n    {c['snippet']}"
        lines.append(line)
    return "\n".join(lines)


def _attach_sources(item: dict, candidates: list[dict]) -> dict:
    refs = []
    for idx in item.get("sources") or []:
        try:
            c = candidates[int(idx)]
        except (ValueError, TypeError, IndexError):
            continue
        refs.append({"title": c["title"], "source": c["source"], "url": c["url"], "tier": c.get("tier")})
    item["sources"] = refs
    if item.get("label") not in LABELS:
        item["label"] = "社会・暮らし"
    try:
        item["importance"] = max(1, min(3, int(item.get("importance", 2))))
    except (TypeError, ValueError):
        item["importance"] = 2
    return item


def analyze_topic(llm: LLM, section: str, topic: str, candidates: list[dict], n: int) -> list[dict]:
    if not candidates:
        return []
    if llm.is_mock:
        return [_mock_item(c, i) for i, c in enumerate(candidates[:n])]
    user = (
        f"欄: {section}\nテーマ: {topic}\n選ぶ件数: 最大{n}件（重要なものが少なければ減らしてよい）\n\n"
        f"ニュース候補:\n{_candidates_text(candidates)}"
    )
    data = llm.generate_json(SYSTEM_ITEMS, user)
    items = [_attach_sources(it, candidates) for it in data.get("items", []) if isinstance(it, dict)]
    items = [it for it in items if it.get("headline")]
    return sorted(items, key=lambda it: -it["importance"])[:n]


def outlook(llm: LLM, sections: dict, interests: list[str], previous: dict | None) -> dict:
    if llm.is_mock:
        return _mock_outlook(sections)
    digest = {
        name: [
            {"topic": t["topic"], "label": it["label"], "headline": it["headline"], "summary": it.get("summary", "")}
            for t in topics for it in t["items"]
        ]
        for name, topics in sections.items()
    }
    user = f"読者の興味領域: {', '.join(interests) or '特になし'}\n\n今朝のニュース:\n{json.dumps(digest, ensure_ascii=False, indent=1)}"
    if previous:
        user += f"\n\n前日の考察（big_picture）:\n{previous.get('big_picture', '')}"
    return llm.generate_json(SYSTEM_OUTLOOK, user)


SYSTEM_QUERIES = """与えられた各テーマについて、Googleニュースで最新記事を探すための検索キーワードを作ってください。
- ja: 日本語版の検索語。表記ゆれや「・」区切りは OR でつなぐ（例: "Web3・ブロックチェーン" → "Web3 OR ブロックチェーン"）
- en: 英語版の検索語。短く一般的な英語表現（例: "生成AI" → "generative AI"）
出力形式(JSON): {"テーマ": {"ja": "", "en": ""}}"""


def search_queries(llm: LLM, topics: list[str]) -> dict[str, dict]:
    """テーマごとの日本語・英語の検索キーワード。失敗時やモック時はテーマ名をそのまま使う。"""
    fallback = {t: {"ja": t, "en": t} for t in topics}
    if not topics or llm.is_mock:
        return fallback
    data = llm.generate_json(SYSTEM_QUERIES, json.dumps(topics, ensure_ascii=False))
    out = {}
    for t in topics:
        q = data.get(t) if isinstance(data.get(t), dict) else {}
        out[t] = {"ja": str(q.get("ja") or t), "en": str(q.get("en") or t)}
    return out


def _mock_item(c: dict, i: int) -> dict:
    return {
        "label": LABELS[i % len(LABELS)],
        "tag": "#サンプル",
        "headline": c["title"][:30],
        "one_liner": "（モック）LLM未設定のため元記事の見出しをそのまま表示しています。",
        "importance": 3 - i % 3,
        "summary": c.get("snippet") or c["title"],
        "background": "（モック）ここにニュースの背景が入ります。",
        "why_trending": "（モック）ここに「なぜ今話題なのか」が入ります。",
        "story": "（モック）難しい話題の場合、ここに具体的なストーリーで例え話が入ります。" if i == 0 else "",
        "so_what": "（モック）ここに読者への影響と注目点が入ります。",
        "sources": [{"title": c["title"], "source": c["source"], "url": c["url"], "tier": c.get("tier")}],
    }


def _mock_outlook(sections: dict) -> dict:
    heads = [it["headline"] for topics in sections.values() for t in topics for it in t["items"]]
    return {
        "tldr": heads[:3],
        "big_picture": "（モック）LLMのAPIキーを設定すると、ここに今朝のニュース全体から見た時代の流れの考察が入ります。",
        "currents": [{"title": "サンプル潮流", "description": "（モック）複数のニュースをつなぐ構造的な流れ。", "evidence": heads[:2]}],
        "forecasts": [
            {"horizon": "3ヶ月", "prediction": "（モック）短期の見通し", "confidence": "中"},
            {"horizon": "1年", "prediction": "（モック）中期の見通し", "confidence": "中"},
            {"horizon": "5年", "prediction": "（モック）長期の見通し", "confidence": "低"},
        ],
        "watch_points": ["（モック）注目すべき予定・指標"],
        "for_you": "（モック）興味領域に引きつけたアドバイス",
    }
