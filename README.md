# 時代先読み

毎朝6:00(JST)に自動でニュースを集め、LLMが「背景」「なぜ今話題か」「具体的なストーリー」まで解説し、最後に「今後の世界情勢」を考察する自分専用ニュースサイト。

- **1. 自分の興味** — 設定したテーマごとの最新ニュース
- **2. 時事・ビジネス** — 国内・国際・ビジネスなどの時事ネタ
- **3. 今後の世界情勢** — 今朝のニュース全体から見た潮流と 3ヶ月/1年/5年 の見通し

各ニュースには「規制・法律」「資金調達」などの色分けラベルと重要度（必読/注目/余裕があれば）が付き、詳細は「詳しく読む」で開く形式です。

## 仕組み

```
GitHub Actions (毎朝 cron) ─▶ Google News RSS（国内+海外）で候補収集 ─▶ 信頼できる媒体だけに絞る ─▶ LLM で選別・解説・考察
        └─▶ site/data/YYYY-MM-DD.json をコミット ─▶ GitHub Pages に公開
```

サーバー不要・ホスティング無料。費用はLLMのAPI代のみ（Geminiは無料枠あり）。

## セットアップ

1. **APIキーを登録**: Settings → Secrets and variables → Actions → New repository secret
   - `GEMINI_API_KEY`（推奨・[取得](https://aistudio.google.com/apikey)） / `OPENAI_API_KEY` / `ANTHROPIC_API_KEY` のいずれか
   - 複数登録した場合やモデルを変えたい場合は Variables に `LLM_PROVIDER`（gemini/openai/anthropic）・`LLM_MODEL` を設定
2. **GitHub Pages を有効化**: Settings → Pages → Source を「GitHub Actions」に
3. **初回実行**: Actions → daily-digest → Run workflow（以降は毎朝自動）
4. サイト: `https://<ユーザー名>.github.io/jidai-sakiyomi/`

## テーマの変更

サイトの「⚙ 設定」から、プリセットの複数選択や自由入力でテーマを変更できます（初回のみ GitHub の Fine-grained token を入力。権限: 対象リポジトリの Contents と Actions を Read and write）。
`config/topics.json` を直接編集してもOKです。

- `interests`: 自分の興味（自由なキーワード。Google ニュース検索に使われます）
- `general`: 時事・ビジネス（`トップ/国内/国際/ビジネス/テクノロジー/科学/健康/エンタメ/スポーツ` はGoogle ニュースのジャンル、それ以外はキーワード検索）
- `items_per_topic`: 1テーマあたりの記事数

## 情報源の信頼度

`config/sources.json` に登録した媒体の記事だけを収集します（リストにない媒体・`blocked` の媒体は除外）。

- `S`: 通信社・主要紙・公共放送・公的機関・学術誌（Reuters, AP, Bloomberg, FT, WSJ, NYT, BBC, NHK, 日経, 共同, 時事 など）
- `A`: 専門メディア・大手テレビ局・経済誌・大学（TechCrunch, The Verge, ITmedia, 東洋経済 など）
- `global_search_sites`: 海外ニュースの検索で必ず探しにいく主要媒体

ドメインは `nikkei.com`（サブドメインも含む）や `.go.jp`（末尾一致）の形式で書きます。サイトの設定画面からも編集できます。
各テーマで国内（日本語）と海外（英語）の両方を検索し、解説はすべて日本語で出力します。

## ローカル実行

```bash
pip install -r requirements-dev.txt
GEMINI_API_KEY=... python -m collector.main   # キーなしなら --provider mock で動作確認
python -m http.server -d site 8000            # http://localhost:8000
pytest -q
```
