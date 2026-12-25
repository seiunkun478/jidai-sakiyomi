const $ = (s) => document.querySelector(s);

const PRESETS = {
  interests: [
    "生成AI", "AIエージェント", "半導体", "量子コンピュータ", "ロボティクス", "宇宙開発", "核融合・エネルギー",
    "EV・自動運転", "スタートアップ", "VC・資金調達", "Web3・ブロックチェーン", "フィンテック", "サイバーセキュリティ",
    "SaaS", "ゲーム業界", "アニメ・漫画", "音楽業界", "スポーツビジネス", "医療・バイオ", "ヘルスケア", "教育・EdTech",
    "不動産", "投資・資産運用", "暗号資産", "気候変動・脱炭素", "食・農業テック", "ファッション", "旅行・観光",
    "マーケティング", "働き方・HR", "地方創生", "少子高齢化",
  ],
  general: ["トップ", "国内", "国際", "ビジネス", "テクノロジー", "科学", "健康", "エンタメ", "スポーツ",
    "経済・マーケット", "日本の政治", "米国政治", "中国経済", "法改正・規制", "M&A"],
};

const CONFIG_PATH = "config/topics.json";
const SOURCES_PATH = "config/sources.json";
let cfg = { interests: [], general: [], items_per_topic: 3 };
let sha = null;
let src = { tiers: { S: { domains: [] }, A: { domains: [] } }, blocked: [], global_search_sites: [] };
let srcSha = null;
let srcDirty = false;

const SOURCE_LISTS = [
  { title: "S: 最も信頼できる（通信社・主要紙・公共放送・公的機関・学術誌）", get: () => src.tiers.S.domains, set: (v) => (src.tiers.S.domains = v) },
  { title: "A: 信頼できる（専門メディア・テレビ局・経済誌・大学）", get: () => src.tiers.A.domains, set: (v) => (src.tiers.A.domains = v) },
  { title: "除外（広告記事・PR配信など）", get: () => src.blocked, set: (v) => (src.blocked = v) },
  { title: "海外検索で必ず探しにいく媒体", get: () => src.global_search_sites, set: (v) => (src.global_search_sites = v) },
];

function guessRepo() {
  const m = location.hostname.match(/^([^.]+)\.github\.io$/);
  const seg = location.pathname.split("/").filter(Boolean)[0];
  return m && seg ? `${m[1]}/${seg}` : "";
}
const repo = () => localStorage.getItem("gh_repo") || guessRepo();
const token = () => localStorage.getItem("gh_token") || "";

function status(msg, kind = "") {
  const el = $("#status");
  el.textContent = msg;
  el.className = `status ${kind}`;
}

async function gh(path, opts = {}) {
  const r = await fetch(`https://api.github.com/repos/${repo()}/${path}`, {
    ...opts,
    headers: { Accept: "application/vnd.github+json", Authorization: `Bearer ${token()}`, ...(opts.headers || {}) },
  });
  if (!r.ok) throw new Error(`GitHub API ${r.status}: ${(await r.text()).slice(0, 200)}`);
  return r.status === 204 ? null : r.json();
}

const b64encode = (s) => btoa(String.fromCharCode(...new TextEncoder().encode(s)));
const b64decode = (s) => new TextDecoder().decode(Uint8Array.from(atob(s.replace(/\n/g, "")), (c) => c.charCodeAt(0)));

async function load() {
  if (token() && repo()) {
    try {
      const [f, g] = await Promise.all([gh(`contents/${CONFIG_PATH}`), gh(`contents/${SOURCES_PATH}`)]);
      [sha, cfg] = [f.sha, JSON.parse(b64decode(f.content))];
      [srcSha, src] = [g.sha, JSON.parse(b64decode(g.content))];
      return;
    } catch (e) {
      status(`GitHubから読み込めませんでした（${e.message}）。公開中の設定を表示します。`, "error");
    }
  }
  try {
    cfg = await (await fetch("data/topics.json", { cache: "no-cache" })).json();
    src = await (await fetch("data/sources.json", { cache: "no-cache" })).json();
  } catch {}
}

function renderSources() {
  const box = $("#source-lists");
  box.innerHTML = "";
  SOURCE_LISTS.forEach((list) => {
    const wrap = document.createElement("div");
    wrap.className = "source-list";
    wrap.innerHTML = `<h3>${list.title} <span class="muted">${list.get().length}件</span></h3>`;
    const chips = document.createElement("div");
    chips.className = "selected";
    list.get().forEach((d) => {
      const b = document.createElement("button");
      b.className = "chip removable";
      b.textContent = d;
      b.title = "クリックで削除";
      b.onclick = () => {
        list.set(list.get().filter((x) => x !== d));
        srcDirty = true;
        renderSources();
        status("未保存の変更があります");
      };
      chips.append(b);
    });
    const form = document.createElement("form");
    form.className = "add";
    form.innerHTML = `<input placeholder="例: reuters.com" maxlength="80"><button>追加</button>`;
    form.onsubmit = (e) => {
      e.preventDefault();
      const v = form.querySelector("input").value.trim().toLowerCase().replace(/^https?:\/\//, "").replace(/^www\./, "").replace(/\/.*$/, "");
      if (v && !list.get().includes(v)) {
        list.set([...list.get(), v]);
        srcDirty = true;
        renderSources();
        status("未保存の変更があります");
      }
    };
    wrap.append(chips, form);
    box.append(wrap);
  });
}

function render() {
  for (const key of ["interests", "general"]) {
    const sel = $(`#sel-${key}`);
    sel.innerHTML = "";
    if (!cfg[key].length) sel.innerHTML = `<span class="muted">未選択</span>`;
    cfg[key].forEach((t) => {
      const b = document.createElement("button");
      b.className = "chip active removable";
      b.textContent = t;
      b.title = "クリックで削除";
      b.onclick = () => toggle(key, t);
      sel.append(b);
    });
    const pre = $(`#pre-${key}`);
    pre.innerHTML = "";
    PRESETS[key].forEach((t) => {
      const b = document.createElement("button");
      b.className = `chip${cfg[key].includes(t) ? " active" : ""}`;
      b.textContent = t;
      b.onclick = () => toggle(key, t);
      pre.append(b);
    });
  }
  $("#items-per-topic").value = String(cfg.items_per_topic || 3);
  renderSources();
}

function toggle(key, t) {
  cfg[key] = cfg[key].includes(t) ? cfg[key].filter((x) => x !== t) : [...cfg[key], t];
  render();
  status("未保存の変更があります");
}

document.querySelectorAll("form.add").forEach((f) => {
  f.onsubmit = (e) => {
    e.preventDefault();
    const input = f.querySelector("input");
    const v = input.value.trim();
    if (v && !cfg[f.dataset.key].includes(v)) toggle(f.dataset.key, v);
    input.value = "";
  };
});

$("#items-per-topic").onchange = (e) => {
  cfg.items_per_topic = Number(e.target.value);
  status("未保存の変更があります");
};

function requireConn() {
  if (token() && repo()) return true;
  $("#conn").open = true;
  status("先にGitHub接続設定（リポジトリとトークン）を保存してください", "error");
  return false;
}

$("#save-conn").onclick = async () => {
  localStorage.setItem("gh_repo", $("#repo").value.trim());
  localStorage.setItem("gh_token", $("#token").value.trim());
  status("接続設定を保存しました。設定を読み込み直します…");
  const edited = srcDirty ? src : null;
  await load();
  if (edited) src = edited;
  render();
  status("接続OK", "ok");
};

$("#save").onclick = async () => {
  if (!requireConn()) return;
  status("保存中…");
  try {
    if (!sha) sha = (await gh(`contents/${CONFIG_PATH}`)).sha;
    const res = await gh(`contents/${CONFIG_PATH}`, {
      method: "PUT",
      body: JSON.stringify({
        message: "設定を更新",
        content: b64encode(JSON.stringify(cfg, null, 2) + "\n"),
        sha,
      }),
    });
    sha = res.content.sha;
    if (srcDirty) {
      if (!srcSha) srcSha = (await gh(`contents/${SOURCES_PATH}`)).sha;
      const r2 = await gh(`contents/${SOURCES_PATH}`, {
        method: "PUT",
        body: JSON.stringify({ message: "情報源の設定を更新", content: b64encode(JSON.stringify(src, null, 2) + "\n"), sha: srcSha }),
      });
      srcSha = r2.content.sha;
      srcDirty = false;
    }
    status("保存しました。次回の収集から反映されます。", "ok");
  } catch (e) {
    status(`保存に失敗: ${e.message}`, "error");
  }
};

$("#run").onclick = async () => {
  if (!requireConn()) return;
  status("収集を開始しています…");
  try {
    await gh("actions/workflows/daily.yml/dispatches", { method: "POST", body: JSON.stringify({ ref: "main" }) });
    status("収集を開始しました。5〜10分ほどでトップページに反映されます。", "ok");
  } catch (e) {
    status(`開始に失敗: ${e.message}`, "error");
  }
};

(async () => {
  $("#repo").value = repo();
  $("#token").value = token();
  await load();
  render();
})();
