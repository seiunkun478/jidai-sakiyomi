const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const para = (s) => esc(s).replace(/\n+/g, "<br>");

const LABEL_GROUPS = {
  tech: ["新技術", "新製品", "研究成果"],
  money: ["資金調達", "決算・業績", "M&A・提携", "市場動向"],
  law: ["規制・法律", "政策", "選挙・政治", "訴訟", "人事"],
  world: ["国際情勢", "紛争・安全保障"],
  alert: ["事件・事故", "災害・気候"],
  life: ["社会・暮らし", "文化・エンタメ"],
};
const labelClass = (label) => Object.entries(LABEL_GROUPS).find(([, ls]) => ls.includes(label))?.[0] || "life";
const IMPORTANCE = { 3: "必読", 2: "注目", 1: "余裕があれば" };

let dates = [];

async function getJSON(path) {
  const r = await fetch(path, { cache: "no-cache" });
  if (!r.ok) throw new Error(`${path}: ${r.status}`);
  return r.json();
}

function renderCard(it) {
  const node = $("#card-tpl").content.firstElementChild.cloneNode(true);
  node.dataset.importance = it.importance;
  const label = $(".label", node);
  label.textContent = it.label;
  label.classList.add(`label-${labelClass(it.label)}`);
  $(".tag", node).textContent = it.tag || "";
  $(".importance", node).textContent = IMPORTANCE[it.importance] || "";
  $(".importance", node).classList.add(`imp-${it.importance}`);
  $(".headline", node).textContent = it.headline;
  $(".one-liner", node).textContent = it.one_liner || "";

  const blocks = [
    ["要約", it.summary],
    ["背景", it.background],
    ["なぜ今話題？", it.why_trending],
    ["たとえばこんな話", it.story, "story"],
    ["だから何？ 今後の注目点", it.so_what, "sowhat"],
  ].filter(([, v]) => v);
  const srcs = (it.sources || [])
    .map((s) => `<li><a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a> <span class="src">${esc(s.source)}</span></li>`)
    .join("");
  $(".detail", node).innerHTML =
    blocks.map(([h, v, cls]) => `<div class="block ${cls || ""}"><h5>${h}</h5><p>${para(v)}</p></div>`).join("") +
    (srcs ? `<div class="block sources"><h5>ソース</h5><ul>${srcs}</ul></div>` : "");
  return node;
}

function renderPart(key, topics) {
  const part = $(`#${key}`);
  const chips = $(".chips", part);
  const box = $(".topics", part);
  chips.innerHTML = "";
  box.innerHTML = "";
  if (!topics?.length) {
    box.innerHTML = `<p class="muted">テーマが設定されていません。</p>`;
    return;
  }
  const all = document.createElement("button");
  all.textContent = "すべて";
  all.className = "chip active";
  chips.append(all);
  for (const t of topics) {
    const sec = document.createElement("div");
    sec.className = "topic";
    sec.dataset.topic = t.topic;
    sec.innerHTML = `<h3>${esc(t.topic)} <span class="count">${t.items.length}件</span></h3>`;
    if (!t.items.length) sec.insertAdjacentHTML("beforeend", `<p class="muted">目立ったニュースはありませんでした。</p>`);
    t.items.forEach((it) => sec.append(renderCard(it)));
    box.append(sec);

    const chip = document.createElement("button");
    chip.className = "chip";
    chip.textContent = `${t.topic} ${t.items.length}`;
    chip.dataset.topic = t.topic;
    chips.append(chip);
  }
  chips.onclick = (e) => {
    const btn = e.target.closest("button");
    if (!btn) return;
    chips.querySelectorAll(".chip").forEach((c) => c.classList.toggle("active", c === btn));
    box.querySelectorAll(".topic").forEach((s) => (s.hidden = btn.dataset.topic ? s.dataset.topic !== btn.dataset.topic : false));
  };
}

function renderOutlook(o) {
  const body = $("#outlook-body");
  if (!o) {
    body.innerHTML = `<p class="muted">この日の考察はありません。</p>`;
    return;
  }
  const currents = (o.currents || [])
    .map(
      (c) => `<div class="current"><h4>${esc(c.title)}</h4><p>${para(c.description)}</p>${
        c.evidence?.length ? `<ul class="evidence">${c.evidence.map((e) => `<li>${esc(e)}</li>`).join("")}</ul>` : ""
      }</div>`
    )
    .join("");
  const forecasts = (o.forecasts || [])
    .map(
      (f) => `<div class="forecast"><div class="horizon">${esc(f.horizon)}後</div><p>${para(f.prediction)}</p><span class="conf conf-${esc(f.confidence)}">確度 ${esc(f.confidence)}</span></div>`
    )
    .join("");
  body.innerHTML = `
    <div class="big-picture"><h3>時代はいまどう動いているか</h3><p>${para(o.big_picture)}</p></div>
    ${currents ? `<h3>見えてきた潮流</h3><div class="currents">${currents}</div>` : ""}
    ${forecasts ? `<h3>この先どうなるか</h3><div class="forecasts">${forecasts}</div>` : ""}
    ${o.watch_points?.length ? `<h3>注目ポイント</h3><ul class="watch">${o.watch_points.map((w) => `<li>${esc(w)}</li>`).join("")}</ul>` : ""}
    ${o.for_you ? `<div class="for-you"><h3>あなたへのヒント</h3><p>${para(o.for_you)}</p></div>` : ""}`;
}

async function show(date) {
  const d = await getJSON(`data/${date}.json`);
  $("#date-select").value = date;
  history.replaceState(null, "", `#${date}`);
  const tldr = d.outlook?.tldr || [];
  $("#tldr").hidden = !tldr.length;
  $("#tldr-list").innerHTML = tldr.map((t) => `<li>${esc(t)}</li>`).join("");
  $("#meta").textContent = `${d.generated_at?.replace("T", " ") || ""} 生成 ・ ${d.model || ""}${d.errors?.length ? ` ・ 取得失敗 ${d.errors.length}件` : ""}`;
  renderPart("interests", d.sections?.interests);
  renderPart("general", d.sections?.general);
  renderOutlook(d.outlook);
  const i = dates.indexOf(date);
  $("#prev").disabled = i >= dates.length - 1;
  $("#next").disabled = i <= 0;
}

async function init() {
  try {
    dates = (await getJSON("data/index.json")).map((e) => e.date);
  } catch {
    dates = [];
  }
  if (!dates.length) {
    $("#empty").hidden = false;
    document.querySelectorAll(".part, .jump").forEach((el) => (el.hidden = true));
    return;
  }
  const sel = $("#date-select");
  sel.innerHTML = dates.map((d) => `<option value="${d}">${d.replace(/-/g, "/")}</option>`).join("");
  sel.onchange = () => show(sel.value);
  $("#prev").onclick = () => show(dates[dates.indexOf(sel.value) + 1]);
  $("#next").onclick = () => show(dates[dates.indexOf(sel.value) - 1]);
  const fromHash = location.hash.slice(1);
  await show(dates.includes(fromHash) ? fromHash : dates[0]);
}

init();
