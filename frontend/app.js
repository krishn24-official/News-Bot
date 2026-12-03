// News Bot dashboard: plain JS, no build step.
// Draft text comes from AI and outside articles, so it is only ever set with
// textContent, never innerHTML.

const ACCOUNTS = [
  { key: "", label: "All" },
  { key: "anime", label: "Anime" },
  { key: "hollywood", label: "Hollywood" },
  { key: "indian", label: "Bollywood" },
  { key: "dev", label: "Tech" },
  { key: "india_news", label: "India news" },
];
const LABEL = Object.fromEntries(ACCOUNTS.map(a => [a.key, a.label]));

const store = {
  get url() { return (localStorage.getItem("backendUrl") || window.BACKEND_URL || "").replace(/\/+$/, ""); },
  set url(v) { localStorage.setItem("backendUrl", v.replace(/\/+$/, "")); },
  get key() { return localStorage.getItem("dashKey") || ""; },
  set key(v) { v ? localStorage.setItem("dashKey", v) : localStorage.removeItem("dashKey"); },
};

const state = {
  account: "",
  status: "pending",
  drafts: [],
  accounts: {},          // key -> {mode, handle, posts_today}
  pipeline: null,
  online: false,
  refreshTimer: null,
};

const $ = (sel) => document.querySelector(sel);

// ── API ─────────────────────────────────────────────────────────────────────

async function api(path, { method = "GET", timeout = 20000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeout);
  try {
    const res = await fetch(store.url + path, {
      method,
      headers: { "X-Dashboard-Key": store.key },
      signal: ctrl.signal,
    });
    const body = await res.json().catch(() => ({}));
    if (res.status === 401) {
      store.key = "";
      showLogin("Wrong password.");
      throw new Error("Wrong password.");
    }
    if (!res.ok) throw new Error(body.detail || `Server error ${res.status}`);
    return body;
  } finally {
    clearTimeout(timer);
  }
}

// ── Waking the server ───────────────────────────────────────────────────────
// Render's free plan sleeps after 15 minutes without traffic. The first
// request wakes it, which takes up to about a minute.

function setServer(status, text) {
  const dot = $("#server-dot");
  dot.className = "dot " + status;
  $("#server-text").textContent = text;
  state.online = status === "online";
}

async function wakeServer() {
  setServer("waking", "Waking the server… free servers sleep when idle, this can take up to a minute.");
  const started = Date.now();
  while (Date.now() - started < 180000) {
    try {
      const res = await fetch(store.url + "/ping", { signal: AbortSignal.timeout(30000) });
      if (res.ok) {
        setServer("online", "Online");
        return true;
      }
    } catch (_) { /* still asleep */ }
    await new Promise(r => setTimeout(r, 4000));
  }
  setServer("offline", "The server did not answer. Check the backend URL, or open it once in a new tab.");
  return false;
}

// ── Rendering ───────────────────────────────────────────────────────────────

function el(tag, props = {}, children = []) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = v;
    else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const child of children) node.append(child);
  return node;
}

// X's own counting: most Latin text is 1 per character, emoji and CJK are 2.
function xLength(text) {
  let n = 0;
  for (const ch of text) {
    const cp = ch.codePointAt(0);
    const light = cp <= 4351 || (cp >= 8192 && cp <= 8205) || (cp >= 8208 && cp <= 8223) || (cp >= 8242 && cp <= 8247);
    n += light ? 1 : 2;
  }
  return n;
}

function timeAgo(iso) {
  const s = Math.max(0, (Date.now() - new Date(iso).getTime()) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return `${Math.floor(s / 86400)} d ago`;
}

function intentUrl(text) {
  return "https://x.com/intent/post?text=" + encodeURIComponent(text);
}

function renderTabs() {
  const counts = {};
  if (state.status === "pending") {
    for (const d of state.drafts) counts[d.account] = (counts[d.account] || 0) + 1;
  }
  const nav = $("#tabs");
  nav.replaceChildren(...ACCOUNTS.map(({ key, label }) => {
    const count = key ? counts[key] : state.drafts.length;
    const btn = el("button", {
      class: "tab" + (state.account === key ? " active" : ""),
      onclick: () => { state.account = key; render(); },
    }, [label]);
    if (state.status === "pending" && count) btn.append(el("span", { class: "count", text: String(count) }));
    return btn;
  }));
}

function renderBanner() {
  const banner = $("#banner");
  const p = state.pipeline;
  if (p && p.running) {
    banner.textContent = "Fetching news and writing posts… new drafts appear here as they are ready.";
    banner.hidden = false;
  } else {
    banner.hidden = true;
  }
  $("#run-btn").disabled = !state.online || (p && p.running);
  if (p && p.last_finished && state.online) {
    $("#server-text").textContent = `Online · last fetch ${timeAgo(p.last_finished)}`;
  }
}

function renderList() {
  const list = $("#list");
  const drafts = state.drafts.filter(d => !state.account || d.account === state.account);

  if (!drafts.length) {
    const msg = {
      pending: ["Nothing to post right now.", "New drafts arrive every 10 minutes while the server is awake. Tap “Fetch news now” to check sooner."],
      posted: ["Nothing posted yet.", "Drafts you post or mark as done show up here."],
      skipped: ["Nothing skipped.", ""],
    }[state.status];
    list.replaceChildren(el("div", { class: "empty" }, [el("strong", { text: msg[0] }), msg[1]]));
    return;
  }

  list.replaceChildren(...drafts.map(renderCard));
}

function renderCard(d) {
  const card = $("#card-tpl").content.firstElementChild.cloneNode(true);
  card.querySelector(".account").textContent = LABEL[d.account] || d.account;
  card.querySelector(".time").textContent = timeAgo(d.created_at);
  const titleEl = card.querySelector(".title");
  const heading = d.header || d.title || "";
  titleEl.textContent = heading;
  titleEl.hidden = !heading;

  const total = d.tweets.length;
  const parts = card.querySelector(".parts");
  d.tweets.forEach((text, i) => {
    const len = xLength(text);
    const meta = el("div", { class: "part-meta" }, [
      el("span", {
        class: "small " + (len > 280 ? "over" : "muted"),
        text: `${total > 1 ? `${i + 1}/${total} · ` : ""}${len}/280`,
      }),
      el("button", { class: "btn", onclick: () => copy(text) }, ["Copy"]),
    ]);
    parts.append(el("div", { class: "part" }, [text, meta]));
  });

  const actions = card.querySelector(".actions");
  const acct = state.accounts[d.account] || {};

  if (d.status === "pending") {
    const openLabel = total > 1 ? `Open 1/${total} in X` : "Open in X";
    actions.append(
      el("a", {
        class: "btn primary", href: intentUrl(d.tweets[0]), target: "_blank", rel: "noopener",
        onclick: () => toast(total > 1 ? "Post part 1, then reply with the next parts. Tap Done after." : "Tap Post in X, then Done here."),
      }, [openLabel]),
      el("button", { class: "btn good", onclick: () => act(d, "done", "Marked as posted") }, ["Done"]),
      el("button", { class: "btn danger", onclick: () => act(d, "skip", "Skipped") }, ["Skip"]),
    );
    if (acct.mode === "approve" || acct.mode === "auto") {
      actions.append(el("button", {
        class: "btn", onclick: (e) => postViaApi(d, e.currentTarget),
      }, [`Post as @${acct.handle}`]));
    }
  } else {
    if (d.post_url) {
      actions.append(el("a", { class: "posted-link", href: d.post_url, target: "_blank", rel: "noopener" }, ["View on X ↗"]));
    }
    actions.append(el("button", { class: "btn", onclick: () => act(d, "restore", "Moved back to To post") }, ["Move back"]));
  }

  if (d.source_url) {
    actions.append(el("a", { class: "btn ghost", href: d.source_url, target: "_blank", rel: "noopener" }, ["Source"]));
  }
  return card;
}

function render() {
  renderTabs();
  renderBanner();
  renderList();
}

// ── Actions ─────────────────────────────────────────────────────────────────

let toastTimer;
function toast(text) {
  const t = $("#toast");
  t.textContent = text;
  t.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { t.hidden = true; }, 3200);
}

async function copy(text) {
  try {
    await navigator.clipboard.writeText(text);
    toast("Copied");
  } catch (_) {
    toast("Copy failed. Select the text and copy it by hand.");
  }
}

async function act(draft, action, message) {
  try {
    await api(`/api/drafts/${encodeURIComponent(draft.id)}/${action}`, { method: "POST" });
    state.drafts = state.drafts.filter(d => d.id !== draft.id);
    render();
    toast(message);
  } catch (e) {
    toast(e.message);
  }
}

async function postViaApi(draft, button) {
  button.disabled = true;
  button.textContent = "Posting…";
  try {
    const res = await api(`/api/drafts/${encodeURIComponent(draft.id)}/post`, { method: "POST", timeout: 60000 });
    state.drafts = state.drafts.filter(d => d.id !== draft.id);
    render();
    toast(res.error ? `Posted, but: ${res.error}` : "Posted to X");
  } catch (e) {
    button.disabled = false;
    button.textContent = "Try again";
    toast(e.message);
  }
}

async function runNow() {
  try {
    const res = await api("/api/run", { method: "POST" });
    toast(res.message);
    await refresh();
  } catch (e) {
    toast(e.message);
  }
}

// ── Loading ─────────────────────────────────────────────────────────────────

async function refresh() {
  if (!state.online && !(await wakeServer())) return;
  try {
    const [status, drafts] = await Promise.all([
      api("/api/status"),
      api(`/api/drafts?status=${state.status}&limit=200`),
    ]);
    state.pipeline = status.pipeline;
    state.accounts = Object.fromEntries(status.accounts.map(a => [a.key, a]));
    state.drafts = drafts.drafts;
    render();
  } catch (e) {
    if (e.name === "AbortError" || e instanceof TypeError) {
      // The server fell asleep or the network dropped: wake it again.
      if (await wakeServer()) return refresh();
    } else {
      toast(e.message);
    }
  }
  scheduleRefresh();
}

function scheduleRefresh() {
  clearTimeout(state.refreshTimer);
  // Faster while a fetch is running, so new drafts show up quickly.
  // Refreshing every minute also keeps the server awake while this page is open.
  const ms = state.pipeline && state.pipeline.running ? 15000 : 60000;
  state.refreshTimer = setTimeout(refresh, ms);
}

function showLogin(error = "") {
  $("#app").hidden = true;
  $("#login").hidden = false;
  $("#backend-url").value = store.url;
  $("#login-error").textContent = error;
  if (!store.url || store.url.includes("localhost")) $("#login details").open = true;
}

async function showApp() {
  $("#login").hidden = true;
  $("#app").hidden = false;
  render();
  await refresh();
}

function init() {
  $("#login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    const url = $("#backend-url").value.trim();
    if (url) store.url = url;
    store.key = $("#password").value;
    $("#login-error").textContent = "";
    await showApp();
  });
  $("#logout-btn").addEventListener("click", () => { store.key = ""; showLogin(); });
  $("#run-btn").addEventListener("click", runNow);
  document.querySelectorAll(".filters .chip").forEach(chip => {
    chip.addEventListener("click", () => {
      document.querySelectorAll(".filters .chip").forEach(c => c.classList.toggle("active", c === chip));
      state.status = chip.dataset.status;
      state.drafts = [];
      render();
      refresh();
    });
  });
  // Coming back to the tab: refresh right away (and wake the server if it slept).
  document.addEventListener("visibilitychange", () => {
    if (!document.hidden && !$("#app").hidden) refresh();
  });

  // Start waking the server immediately, even before sign-in finishes.
  if (store.url) fetch(store.url + "/ping").catch(() => {});

  if (store.key) showApp(); else showLogin();
}

init();
