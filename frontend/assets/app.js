const API_BASE = (window.PATENTBRIDGE_API_BASE || localStorage.getItem("patentbridge_api_base") || "").replace(/\/$/, "");
const API = `${API_BASE}/api/v1`;
const AUTH_TOKEN_KEY = "patentbridge_token";
const STORAGE_KEY = "patentbridge_entities";
const ACTIVE_KEY = "patentbridge_active_entity";
const DISCOVER_PAGE_SIZE = 8;

let currentUser = null;
let discoverPageState = { nextOffset: 0, hasMore: false, loading: false };

const SAMPLE_PATENTS = [
  "IN202241012345",
  "IN202141056789",
  "IN202041078901",
  "IN202341023456",
  "IN202041089012",
];

let pollTimer = null;

function loadEntities() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY) || "[]");
  } catch {
    return [];
  }
}

function saveEntities(list) {
  localStorage.setItem(STORAGE_KEY, JSON.stringify(list));
}

function getToken() {
  return localStorage.getItem(AUTH_TOKEN_KEY);
}

function applySession(auth) {
  localStorage.setItem(AUTH_TOKEN_KEY, auth.access_token);
  currentUser = auth.entity;
  localStorage.setItem(ACTIVE_KEY, auth.entity.id);
  const list = loadEntities();
  if (!list.find((e) => e.id === auth.entity.id)) {
    list.push({
      id: auth.entity.id,
      profile_code: auth.entity.profile_code,
      name: auth.entity.name,
      intent: auth.entity.intent,
      org_type: auth.entity.org_type,
    });
    saveEntities(list);
  }
  document.getElementById("appShell").hidden = false;
  document.getElementById("authScreen").hidden = true;
  renderSessionBar();
  renderEntityChips();
  renderAccountPanel();
  updatePatentPanelForOrg();
}

function canSyncPi360() {
  return (currentUser?.org_type || "").toLowerCase() === "university";
}

function updatePatentPanelForOrg() {
  const canSync = canSyncPi360();
  const syncBtn = document.getElementById("syncPi360Btn");
  if (syncBtn) syncBtn.hidden = !canSync;

  const importHint = document.querySelector("#panel-patents .flow-step:first-child span:last-child");
  if (importHint) {
    importHint.textContent = canSync
      ? "Sync or enter patent numbers"
      : "Enter patent numbers or upload JSON";
  }

  const panelHint = document.querySelector("#panel-patents > .card > .hint");
  if (panelHint) {
    panelHint.textContent = canSync
      ? "Add patent numbers, retrieve patent details, then let AI summarise, classify, and prepare your portfolio for matching."
      : "Use Discover to find IP, or add your own patent numbers below so AI can prepare your portfolio.";
  }
}

function clearLocalSession() {
  localStorage.removeItem(AUTH_TOKEN_KEY);
  localStorage.removeItem(STORAGE_KEY);
  localStorage.removeItem(ACTIVE_KEY);
  sessionStorage.removeItem("patentbridge_passed_slices");
}

function logout() {
  clearLocalSession();
  currentUser = null;
  document.getElementById("appShell").hidden = true;
  document.getElementById("authScreen").hidden = false;
}

function renderSessionBar() {
  const el = document.getElementById("activeEntityLabel");
  if (!el || !currentUser) return;
  const intentLabel =
    currentUser.intent === "sell"
      ? "Selling IP"
      : currentUser.intent === "buy"
        ? "Acquiring IP"
        : currentUser.intent;
  el.textContent = `${currentUser.name} · ${intentLabel}`;
}

function getActiveId() {
  return currentUser?.id || localStorage.getItem(ACTIVE_KEY);
}

function setActiveId(id) {
  if (id) localStorage.setItem(ACTIVE_KEY, id);
  else localStorage.removeItem(ACTIVE_KEY);
  renderEntityChips();
}

function addEntity(entity) {
  const list = loadEntities();
  if (!list.find((e) => e.id === entity.id)) {
    list.push({
      id: entity.id,
      profile_code: entity.profile_code,
      name: entity.name,
      intent: entity.intent,
      org_type: entity.org_type,
    });
    saveEntities(list);
  }
  setActiveId(entity.id);
}

function toast(msg, type = "success") {
  const el = document.createElement("div");
  el.className = `toast ${type}`;
  el.textContent = msg;
  document.body.appendChild(el);
  setTimeout(() => el.remove(), 4500);
}

async function api(path, options = {}) {
  const headers = { "Content-Type": "application/json", ...options.headers };
  const token = getToken();
  if (token) headers.Authorization = `Bearer ${token}`;
  const res = await fetch(`${API}${path}`, {
    headers,
    ...options,
  });
  let data = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = { detail: text };
    }
  }
  if (!res.ok) {
    const detail = data?.detail;
    const msg =
      typeof detail === "string"
        ? detail
        : Array.isArray(detail)
          ? detail.map((d) => d.msg || JSON.stringify(d)).join("; ")
          : `HTTP ${res.status}`;
    throw new Error(msg);
  }
  return data;
}

async function bootstrapSession() {
  const token = getToken();
  if (!token) {
    document.getElementById("authScreen").hidden = false;
    document.getElementById("appShell").hidden = true;
    return;
  }
  try {
    const entity = await api("/auth/me");
    currentUser = entity;
    document.getElementById("appShell").hidden = false;
    document.getElementById("authScreen").hidden = true;
    renderSessionBar();
    renderAccountPanel();
    updatePatentPanelForOrg();
    showPanel("matches");
    loadMatches();
  } catch {
    logout();
  }
}

async function loginSubmit(e) {
  e.preventDefault();
  const errEl = document.getElementById("authError");
  errEl.hidden = true;
  try {
    const auth = await api("/auth/login", {
      method: "POST",
      body: JSON.stringify({
        contact_email: document.getElementById("loginEmail").value,
        password: document.getElementById("loginPassword").value,
      }),
    });
    applySession(auth);
    toast("Welcome back");
    showPanel("matches");
    loadMatches();
  } catch (err) {
    errEl.textContent = err.message;
    errEl.hidden = false;
  }
}

async function registerAuthSubmit(e) {
  e.preventDefault();
  const errEl = document.getElementById("authError");
  errEl.hidden = true;
  const domains = (document.getElementById("regDomains").value || "")
    .split(",")
    .map((s) => s.trim())
    .filter(Boolean);
  try {
    const auth = await api("/auth/register", {
      method: "POST",
      body: JSON.stringify({
        name: document.getElementById("regName").value,
        contact_email: document.getElementById("regEmail").value,
        password: document.getElementById("regPassword").value,
        org_type: document.getElementById("regOrgType").value,
        entity_type: document.getElementById("regEntityType").value,
        intent: document.getElementById("regIntent").value,
        domains,
      }),
    });
    applySession(auth);
    toast("Account created");
    showPanel("matches");
  } catch (err) {
    errEl.textContent = err.message;
    errEl.hidden = false;
  }
}

function initAuthUi() {
  document.querySelectorAll(".auth-tab").forEach((tab) => {
    tab.addEventListener("click", () => {
      document.querySelectorAll(".auth-tab").forEach((t) => t.classList.remove("active"));
      document.querySelectorAll(".auth-panel").forEach((p) => p.classList.remove("active"));
      tab.classList.add("active");
      document.getElementById(tab.dataset.auth === "login" ? "loginForm" : "authRegisterForm").classList.add("active");
    });
  });
  document.getElementById("loginForm")?.addEventListener("submit", loginSubmit);
  document.getElementById("authRegisterForm")?.addEventListener("submit", registerAuthSubmit);
  document.getElementById("logoutBtn")?.addEventListener("click", logout);
}

async function checkHealth() {
  const el = document.getElementById("apiStatus");
  if (!el) return;
  try {
    const h = await fetch("/health").then((r) => r.json());
    el.textContent = `API ${h.status}`;
    el.className = "badge ok";
  } catch {
    el.textContent = "API offline";
    el.className = "badge err";
  }
}

function renderEntityChips() {
  renderSessionBar();
}

window.showPanel = showPanel;

function showPanel(panelKey) {
  const panel = document.getElementById(`panel-${panelKey}`);
  if (!panel) return;
  document.querySelectorAll("nav.tabs button").forEach((b) => {
    b.classList.toggle("active", b.dataset.panel === panelKey);
  });
  document.querySelectorAll(".panel").forEach((p) => p.classList.remove("active"));
  panel.classList.add("active");
  renderEntityChips();

  if (panelKey === "register") renderAccountPanel();
  if (panelKey === "patents") {
    updatePatentPanelForOrg();
    loadPatents();
  }
  if (panelKey === "matches") loadMatches();
  if (panelKey === "deals") loadDeals();
}

function initTabs() {
  document.querySelectorAll("nav.tabs button").forEach((btn) => {
    btn.addEventListener("click", () => showPanel(btn.dataset.panel));
  });
}

function fillPatentSelect() {
  const sel = document.getElementById("patentNo");
  if (!sel) return;
  sel.innerHTML = SAMPLE_PATENTS.map((p) => `<option value="${p}">${p}</option>`).join("");
}

function renderAccountPanel() {
  const summary = document.getElementById("accountSummary");
  const legacyForm = document.getElementById("registerForm");
  if (!summary) return;
  if (!currentUser) {
    summary.hidden = true;
    if (legacyForm) legacyForm.hidden = false;
    return;
  }
  if (legacyForm) legacyForm.hidden = true;
  summary.hidden = false;
  summary.innerHTML = `
    <dl class="account-dl">
      <dt>Profile code</dt><dd><strong>${currentUser.profile_code}</strong></dd>
      <dt>Name</dt><dd>${currentUser.name}</dd>
      <dt>Email</dt><dd>${currentUser.contact_email || "-"}</dd>
      <dt>Org type</dt><dd>${currentUser.org_type}</dd>
      <dt>Entity type</dt><dd>${currentUser.entity_type}</dd>
      <dt>Intent</dt><dd>${currentUser.intent}</dd>
      <dt>Domains</dt><dd>${(currentUser.domains || []).join(", ") || "-"}</dd>
    </dl>
    <p class="hint">New organisation? Log out and use <strong>Register (step 1)</strong> on the sign-in screen.</p>
  `;
  document.getElementById("registerResult").innerHTML = "";
}

async function registerEntity(e) {
  e.preventDefault();
  toast("Use Log out, then Register on the sign-in screen to create a new organisation.", "error");
}

async function verifyEntity() {
  const id = getActiveId();
  if (!id) return toast("Select an entity first", "error");
  try {
    const v = await api(`/entities/${id}/verify`, { method: "POST" });
    toast(v.verified ? "Verified" : "Verification pending");
  } catch (err) {
    toast(err.message, "error");
  }
}

async function loadProfile() {
  const id = getActiveId();
  const root = document.getElementById("profileResult");
  if (!id) return toast("Select an entity first", "error");
  try {
    const p = await api("/me/profile");
    root.innerHTML = `<pre class="json">${JSON.stringify(p, null, 2)}</pre>`;
  } catch (err) {
    toast(err.message, "error");
  }
}

async function ingestPatent(e) {
  e.preventDefault();
  const id = getActiveId();
  if (!id) return toast("Log in first", "error");
  const patent_no = document.getElementById("patentNo").value;
  try {
    const res = await api("/me/patents/ingest", {
      method: "POST",
      body: JSON.stringify({ patent_no }),
    });
    toast(`Patent queued: ${res.patent_no}`);
    startPatentPolling();
    loadPatents();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function reclassifyPatentDomains() {
  if (!getToken()) return toast("Log in as the university (sell) account first", "error");
  setPatentWorkflowBanner("Classifying domains from titles and AI summaries…");
  try {
    const res = await api("/me/patents/reclassify-domains", { method: "POST" });
    toast(res.message || `Updated ${res.domains_updated} patents`);
    loadPatents();
    if (typeof loadMatches === "function") loadMatches();
  } catch (err) {
    setPatentWorkflowBanner(err.message, "warn");
    toast(err.message, "error");
  }
}

async function syncPi360Patents() {
  if (!getToken()) {
    return toast("Log in first", "error");
  }
  if (!canSyncPi360()) {
    return toast("PI-360 sync is only for university accounts.", "error");
  }
  setPatentWorkflowBanner("Syncing patents from PI-360…");
  try {
    const res = await api("/me/patents/sync-pi360", { method: "POST" });
    toast(
      `PI-360: ${res.total_fetched} fetched, ${res.created} new, ${res.skipped} already in system`
    );
    setPatentWorkflowBanner(
      `Synced ${res.created} new patent(s). AI processing is running — refresh in a minute, then Classify domains.`,
      "success"
    );
    startPatentPolling();
    loadPatents();
  } catch (err) {
    setPatentWorkflowBanner(err.message, "warn");
    toast(err.message, "error");
  }
}

async function bulkIngestPatents() {
  const raw = document.getElementById("bulkPatentJson")?.value?.trim();
  const out = document.getElementById("bulkIngestResult");
  if (!raw) return toast("Paste patents JSON first", "error");
  if (!getToken()) return toast("Log in as university (sell) first", "error");
  let body;
  try {
    body = JSON.parse(raw);
    if (Array.isArray(body)) body = { patents: body };
    if (!body.patents?.length) throw new Error("Need a patents array");
  } catch (err) {
    return toast(`Invalid JSON: ${err.message}`, "error");
  }
  if (body.patents.length > 200) {
    return toast("Max 200 patents per upload. Split into batches.", "error");
  }
  try {
    const res = await api("/me/patents/bulk-ingest", {
      method: "POST",
      body: JSON.stringify(body),
    });
    if (out) out.textContent = JSON.stringify(res, null, 2);
    toast(`Imported: ${res.created} created, ${res.skipped} skipped`);
    startPatentPolling();
    loadPatents();
  } catch (err) {
    toast(err.message, "error");
  }
}

function setPatentWorkflowBanner(message, kind = "") {
  const el = document.getElementById("patentWorkflowBanner");
  if (!el) return;
  if (!message) {
    el.hidden = true;
    el.textContent = "";
    el.className = "status-banner";
    return;
  }
  el.hidden = false;
  el.textContent = message;
  el.className = `status-banner${kind ? ` ${kind}` : ""}`;
}

function updatePatentWorkflowBanner(patents, domainSummary) {
  if (!patents?.length) {
    setPatentWorkflowBanner(
      canSyncPi360()
        ? "No patents yet — sync your catalogue or add patent numbers manually."
        : "No patents on this account. Open Discover to browse AI-prepared patent portfolios.",
      "warn"
    );
    return;
  }
  const pending = patents.filter(
    (p) => p.processing_status !== "completed" && p.processing_status !== "failed"
  ).length;
  const missingDomain = patents.filter((p) => !p.domain_l1).length;
  if (pending > 0) {
    setPatentWorkflowBanner(
      `${pending} patent(s) still processing — AI is preparing summaries and embeddings, then refresh.`,
      "warn"
    );
    return;
  }
  if (missingDomain > 0) {
    setPatentWorkflowBanner(
      `${missingDomain} patent(s) need domain/industry classification — click Classify domains, then open Discover.`,
      "warn"
    );
    return;
  }
  const areas = domainSummary?.distinct_domains ?? new Set(patents.map((p) => p.domain_l1).filter(Boolean)).size;
  setPatentWorkflowBanner(
    `Portfolio ready — ${patents.length} patents across ${areas} domain/industry area(s). Matching can now surface explore-or-miss opportunities in Discover.`,
    "success"
  );
}

function renderPatentCard(p) {
  const domainL1 = p.domain_l1?.trim();
  const domainL2 = p.domain_l2?.trim();
  const domainTags = domainL1
    ? `<span class="tag domain">${escapeHtml(domainL1)}</span>${
        domainL2 ? `<span class="tag domain">${escapeHtml(domainL2)}</span>` : ""
      }`
    : `<span class="tag domain-missing">No domain — classify</span>`;
  return `
    <li class="patent-card">
      <div class="patent-card-top">
        <span class="patent-card-id">${escapeHtml(p.patent_no)}</span>
        <span class="status-pill ${p.processing_status}">${p.processing_status}</span>
      </div>
      <p class="patent-card-title">${escapeHtml(p.title || "Untitled")}</p>
      ${
        p.summary_short
          ? `<p class="patent-card-summary">${escapeHtml(p.summary_short)}</p>`
          : `<p class="patent-card-summary">AI summary pending…</p>`
      }
      <div class="patent-card-tags">
        ${domainTags}
        <span class="tag trl">TRL ${p.trl_score ?? "—"}</span>
      </div>
      <div class="patent-card-actions">
        <button type="button" class="btn btn-secondary btn-sm" data-summaries="${p.id}">Compare summaries</button>
        <button type="button" class="btn btn-secondary btn-sm" data-reprocess="${p.id}">Reprocess</button>
      </div>
      <div id="sum-${p.id}" class="summary-compare" style="display:none"></div>
    </li>`;
}

function renderPortfolioDomainSummary(ds) {
  if (!ds || !ds.total_patents) return "";
  const breakdown = (ds.breakdown || [])
    .slice(0, 10)
    .map(
      (row) =>
        `<li><span class="portfolio-domain-name">${escapeHtml(row.domain)}</span><span class="portfolio-domain-count">${row.patent_count}</span></li>`
    )
    .join("");
  const chips = (ds.summary_domains || [])
    .map((d) => `<span class="tag domain">${escapeHtml(d)}</span>`)
    .join("");
  return `
    <div class="portfolio-domain-summary card-inset">
      <h3 class="portfolio-domain-title">Portfolio domains</h3>
      <p class="hint portfolio-domain-lead">
        ${ds.distinct_domains} technology areas across ${ds.total_patents} patents
        (${ds.pending_classification} still classifying). Matching uses all classified domains, not just these top tags.
      </p>
      <div class="portfolio-domain-chips">${chips || '<span class="hint">Domains appear after AI processing</span>'}</div>
      ${
        breakdown
          ? `<ul class="portfolio-domain-breakdown">${breakdown}</ul>`
          : ""
      }
    </div>`;
}

async function loadPatents() {
  const id = getActiveId();
  const root = document.getElementById("patentList");
  if (!root) return;
  if (!id) {
    root.innerHTML = '<p class="empty">Select an active entity.</p>';
    return;
  }
  try {
    const data = await api("/me/patents");
    if (!data.patents.length) {
      updatePatentWorkflowBanner([], null);
      root.innerHTML = canSyncPi360()
        ? '<p class="empty">No patents yet. Use Sync PI-360 or manual import above.</p>'
        : '<p class="empty">No patents on this account. Use <strong>Discover</strong> to find AI-matched patent portfolios from other entities.</p>';
      return;
    }
    const ds = data.domain_summary;
    updatePatentWorkflowBanner(data.patents, ds);
    const domainSummaryHtml = ds ? renderPortfolioDomainSummary(ds) : "";
    root.innerHTML = `
      ${domainSummaryHtml}
      <div class="patent-list-header">
        <h3>Your patents</h3>
        <span class="patent-list-count">${data.patents.length} total</span>
      </div>
      <ul class="patent-cards">${data.patents.map(renderPatentCard).join("")}</ul>`;
    root.querySelectorAll("[data-reprocess]").forEach((btn) => {
      btn.addEventListener("click", () => reprocessPatent(btn.dataset.reprocess));
    });
    root.querySelectorAll("[data-summaries]").forEach((btn) => {
      btn.addEventListener("click", () => togglePatentSummaries(btn.dataset.summaries));
    });
  } catch (err) {
    root.innerHTML = `<p class="empty">${err.message}</p>`;
  }
}

async function togglePatentSummaries(patentId) {
  const box = document.getElementById(`sum-${patentId}`);
  if (!box) return;
  if (box.style.display === "block") {
    box.style.display = "none";
    return;
  }
  try {
    const p = await api(`/patents/${patentId}`);
    const claim = claimExcerpt(p);
    box.innerHTML = `
      <blockquote><cite>Original claim</cite>${escapeHtml(claim.slice(0, 500))}</blockquote>
      <blockquote class="bd"><cite>BD short</cite>${escapeHtml(p.summary_short || "-")}</blockquote>
      <blockquote class="bd"><cite>BD long</cite>${escapeHtml(p.summary_long || "-")}</blockquote>`;
    box.style.display = "block";
  } catch (err) {
    toast(err.message, "error");
  }
}

function claimExcerpt(patent) {
  const claims = patent.claims;
  if (!Array.isArray(claims) || !claims.length) return "No claim on file";
  const c0 = claims[0];
  return typeof c0 === "string" ? c0 : c0.text || c0.claim || JSON.stringify(c0);
}

function escapeHtml(s) {
  return String(s).replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;");
}

function renderAlgorithmBreakdown(b, totalScore) {
  const semantic = b.semantic ?? 0;
  const domain = b.domain_overlap ?? 0;
  const intent = b.intent ?? 0;
  const trl = b.trl ?? 0;
  const total =
    totalScore ?? b.total ?? 0.4 * semantic + 0.35 * domain + 0.15 * intent + 0.1 * trl;
  const items = [
    { label: "Semantic fit", weight: 0.4, value: semantic, color: "#2dd4bf" },
    { label: "Domain overlap", weight: 0.35, value: domain, color: "#a78bfa" },
    { label: "Intent alignment", weight: 0.15, value: intent, color: "#fb923c" },
    { label: "TRL compatibility", weight: 0.1, value: trl, color: "#4ade80" },
  ];
  return `
    <div class="algo-formula">Score = 40% semantic + 35% domain + 15% intent + 10% TRL</div>
    ${items
      .map((item) => {
        const pct = Math.round(item.value * 100);
        const contrib = (item.weight * item.value * 100).toFixed(1);
        return `<div class="algo-row">
          <div class="algo-label"><span>${item.label}</span><span>${(item.weight * 100).toFixed(0)}% weight</span></div>
          <div class="algo-bar-track"><div class="algo-bar-fill" style="width:${pct}%;background:${item.color}"></div></div>
          <span class="algo-contrib">+${contrib} pts</span>
        </div>`;
      })
      .join("")}
    <p class="algo-total">Match <strong>${(total * 100).toFixed(1)}%</strong></p>`;
}

window.renderAlgorithmBreakdown = renderAlgorithmBreakdown;

async function reprocessPatent(patentId) {
  try {
    await api(`/patents/${patentId}/reprocess`, { method: "POST" });
    toast("Reprocessing queued");
    loadPatents();
  } catch (err) {
    toast(err.message, "error");
  }
}

function startPatentPolling() {
  if (pollTimer) clearInterval(pollTimer);
  let n = 0;
  pollTimer = setInterval(() => {
    n += 1;
    if (document.getElementById("panel-patents")?.classList.contains("active")) loadPatents();
    if (n > 40) clearInterval(pollTimer);
  }, 5000);
}

let matchViewMode = "swipe";

function setMatchViewMode(mode) {
  matchViewMode = mode;
  const swipeBtn = document.getElementById("matchViewSwipe");
  const listBtn = document.getElementById("matchViewList");
  swipeBtn?.classList.toggle("active", mode === "swipe");
  listBtn?.classList.toggle("active", mode === "list");
  swipeBtn?.setAttribute("aria-selected", mode === "swipe" ? "true" : "false");
  listBtn?.setAttribute("aria-selected", mode === "list" ? "true" : "false");
  loadMatches();
}

function renderMatchList(matches) {
  return `<ul class="discover-list">${matches
    .map((m) => {
      const cp = m.counterpart_revealed || m.counterpart_profile || {};
      const pct = Math.round((m.score || 0) * 100);
      const focus = m.focus_domain || cp.primary_domains?.[0] || "Portfolio";
      const breakdown =
        typeof window.renderAlgorithmBreakdown === "function"
          ? window.renderAlgorithmBreakdown(m.score_breakdown, m.score)
          : "";
      return `<li class="discover-list-item">
        <div class="discover-list-score" style="--pct:${pct}" aria-label="${pct} percent match"><span>${pct}</span><small>%</small></div>
        <div class="discover-list-body">
          <div class="discover-list-top">
            <strong>${escapeHtml(focus)}</strong>
            ${m.counterpart_revealed ? '<span class="anon-badge revealed-id">Revealed</span>' : '<span class="anon-badge hidden-id">Hidden</span>'}
          </div>
          <p class="discover-list-meta">${escapeHtml(cp.org_type || "—")} · ${escapeHtml(cp.intent || "—")} · ${escapeHtml(cp.profile_code || "anon")}</p>
          <div class="discover-list-bar" role="presentation"><span style="width:${pct}%"></span></div>
          ${breakdown ? `<div class="discover-list-breakdown">${breakdown}</div>` : ""}
        </div>
        <div class="discover-list-actions">
          <button type="button" class="discover-tool-btn discover-tool-btn--primary" data-explore="${m.id}">Like</button>
          <button type="button" class="discover-tool-btn" data-pass="${m.id}">Pass</button>
        </div>
      </li>`;
    })
    .join("")}</ul>`;
}


function renderMatchDiagnostics(d) {
  if (!d) return "";
  return `
    <div class="match-diagnostics">
      <p><strong>${escapeHtml(d.profile_code)}</strong>  |  intent <code>${escapeHtml(d.intent)}</code></p>
      <ul class="diag-stats">
        <li>Patents: ${d.patent_total} total  |  ${d.patents_completed} AI completed  |  ${d.patents_pending} pending  |  ${d.patents_failed} failed</li>
        <li>Portfolio vector: ${d.has_portfolio_embedding ? "ready" : "missing"}</li>
        <li>Eligible counterparts: ${d.eligible_counterparts}</li>
      </ul>
      <ul class="diag-hints">${(d.hints || []).map((h) => `<li>${escapeHtml(h)}</li>`).join("")}</ul>
    </div>`;
}

async function loadMatches() {
  const id = getActiveId();
  const root = document.getElementById("matchList");
  if (!root) return;
  if (!id) {
    root.innerHTML = '<p class="empty">Log in to discover portfolio matches.</p>';
    return;
  }
  root.innerHTML =
    typeof window.renderDiscoverSkeleton === "function"
      ? window.renderDiscoverSkeleton()
      : '<p class="empty">Finding matches...</p>';
  try {
    discoverPageState = { nextOffset: 0, hasMore: false, loading: false };
    const data = await api(`/me/matches?deck_limit=${DISCOVER_PAGE_SIZE}&deck_offset=0`);
    discoverPageState = {
      nextOffset: (data.deck_offset || 0) + (data.deck?.length || 0),
      hasMore: !!data.deck_has_more,
      loading: false,
    };
    const deckItems =
      data.deck?.length > 0
        ? data.deck.map((item) => ({ ...item, id: item.match_id }))
        : data.matches.filter((m) => m.status !== "passed" && m.status !== "closed");

    if (!deckItems.length && !data.matches.length) {
      const diag = data.diagnostics ? renderMatchDiagnostics(data.diagnostics) : "";
      root.innerHTML = `
        <p class="empty">No matches yet. For buyers, add focus domains in Account and refresh. For sellers, add/classify patents so their portfolio can appear in Discover.</p>
        ${diag}`;
      return;
    }

    if (matchViewMode === "swipe") {
      if (typeof window.renderDiscoverDeck !== "function") {
        root.innerHTML = '<p class="empty">Discover UI failed to load. Hard-refresh the page.</p>';
        return;
      }
      root.innerHTML = window.renderDiscoverDeck(deckItems, data);
      window.initDiscoverDeck?.();
      return;
    }

    root.innerHTML = renderMatchList(data.matches);
    root.querySelectorAll("[data-explore]").forEach((btn) => {
      btn.addEventListener("click", () => matchAction(btn.dataset.explore, "explore"));
    });
    root.querySelectorAll("[data-pass]").forEach((btn) => {
      btn.addEventListener("click", () => matchAction(btn.dataset.pass, "pass"));
    });
  } catch (err) {
    root.innerHTML = `<p class="empty">${escapeHtml(err.message)}</p>`;
  }
}

async function loadMoreDiscoverMatches() {
  if (discoverPageState.loading || !discoverPageState.hasMore) return;
  discoverPageState.loading = true;
  try {
    const data = await api(
      `/me/matches?deck_limit=${DISCOVER_PAGE_SIZE}&deck_offset=${discoverPageState.nextOffset}`,
    );
    const deckItems = (data.deck || []).map((item) => ({ ...item, id: item.match_id }));
    discoverPageState.nextOffset = (data.deck_offset || discoverPageState.nextOffset) + deckItems.length;
    discoverPageState.hasMore = !!data.deck_has_more;
    window.appendDiscoverDeckItems?.(deckItems, data);
  } finally {
    discoverPageState.loading = false;
  }
}

window.loadMoreDiscoverMatches = loadMoreDiscoverMatches;

async function matchAction(matchId, action, options = {}) {
  const id = getActiveId();
  if (!id) {
    toast("Log in first", "error");
    return null;
  }
  try {
    const res = await api(`/me/matches/${matchId}/action`, {
      method: "POST",
      body: JSON.stringify({ entity_id: id, action }),
    });
    if (!options.silent) {
      toast(`Match: ${action}`);
      loadMatches();
    }
    return res;
  } catch (err) {
    toast(err.message, "error");
    throw err;
  }
}

async function showMatchDetail(matchId) {
  const id = getActiveId();
  const pre = document.getElementById(`detail-${matchId}`);
  if (!pre) return;
  try {
    const detail = await api(`/me/matches/${matchId}`);
    pre.style.display = "block";
    pre.textContent = JSON.stringify(detail, null, 2);
  } catch (err) {
    toast(err.message, "error");
  }
}

async function recordDeal(e) {
  e.preventDefault();
  const fd = new FormData(e.target);
  const body = {
    negotiation_id: fd.get("negotiation_id"),
    deal_type: fd.get("deal_type"),
    consideration_inr: fd.get("consideration_inr") ? parseFloat(fd.get("consideration_inr")) : null,
    patent_ids: (fd.get("patent_ids") || "").split(",").map((s) => s.trim()).filter(Boolean),
    notes: fd.get("notes") || null,
  };
  try {
    const deal = await api("/me/deals", { method: "POST", body: JSON.stringify(body) });
    document.getElementById("dealResult").innerHTML = `<pre class="json">${JSON.stringify(deal, null, 2)}</pre>`;
    toast("Deal recorded");
    loadDeals();
  } catch (err) {
    toast(err.message, "error");
  }
}

async function loadDeals() {
  const id = getActiveId();
  const root = document.getElementById("dealList");
  if (!root) return;
  if (!id) {
    root.innerHTML = '<p class="empty">Select an active entity.</p>';
    return;
  }
  try {
    const data = await api("/me/deals");
    root.innerHTML = data.deals.length
      ? `<ul class="list">${data.deals.map((d) => `<li><strong>${d.deal_type}</strong></li>`).join("")}</ul>`
      : '<p class="empty">No deals yet.</p>';
  } catch (err) {
    root.innerHTML = `<p class="empty">${err.message}</p>`;
  }
}

function init() {
  initAuthUi();
  bootstrapSession();
  checkHealth();
  setInterval(checkHealth, 30000);
  initTabs();
  fillPatentSelect();
  renderEntityChips();
  document.getElementById("registerForm")?.addEventListener("submit", registerEntity);
  document.getElementById("verifyBtn")?.addEventListener("click", verifyEntity);
  document.getElementById("profileBtn")?.addEventListener("click", loadProfile);
  document.getElementById("ingestForm")?.addEventListener("submit", ingestPatent);
  document.getElementById("bulkIngestBtn")?.addEventListener("click", bulkIngestPatents);
  document.getElementById("syncPi360Btn")?.addEventListener("click", syncPi360Patents);
  document.getElementById("reclassifyDomainsBtn")?.addEventListener("click", reclassifyPatentDomains);
  document.getElementById("refreshPatents")?.addEventListener("click", loadPatents);
  document.getElementById("refreshMatches")?.addEventListener("click", loadMatches);
  document.getElementById("resetMatchActionsBtn")?.addEventListener("click", async () => {
    try {
      sessionStorage.removeItem("patentbridge_passed_slices");
      const res = await api("/me/matches/reset-actions", { method: "POST" });
      toast(res.message || "Passes cleared");
      loadMatches();
    } catch (err) {
      toast(err.message, "error");
    }
  });
  document.getElementById("dealForm")?.addEventListener("submit", recordDeal);
  document.getElementById("refreshDeals")?.addEventListener("click", loadDeals);
  document.getElementById("matchViewSwipe")?.addEventListener("click", () => setMatchViewMode("swipe"));
  document.getElementById("matchViewList")?.addEventListener("click", () => setMatchViewMode("list"));
}

document.addEventListener("DOMContentLoaded", init);
