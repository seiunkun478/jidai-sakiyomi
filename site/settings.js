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
let cfg = { interests: [], general: [], items_per_topic: 3 };
let sha = null;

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
      const f = await gh(`contents/${CONFIG_PATH}`);
      sha = f.sha;
      cfg = JSON.parse(b64decode(f.content));
      return;
    } catch (e) {
      status(`GitHubから読み込めませんでした（${e.message}）。公開中の設定を表示します。`, "error");
    }
  }
  try {
    cfg = await (await fetch("data/topics.json", { cache: "no-cache" })).json();
  } catch {}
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
  await load();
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
