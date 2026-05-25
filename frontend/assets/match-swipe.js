/**
 * Premium Discover — portfolio swipe matching
 */

const ICON_PASS = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5" aria-hidden="true"><path d="M18 6L6 18M6 6l12 12"/></svg>`;
const ICON_HEART = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 21.35l-1.45-1.32C5.4 15.36 2 12.28 2 8.5 2 5.42 4.42 3 7.5 3c1.74 0 3.41.81 4.5 2.09C13.09 3.81 14.76 3 16.5 3 19.58 3 22 5.42 22 8.5c0 3.78-3.4 6.86-8.55 11.54L12 21.35z"/></svg>`;
const ICON_STAR = `<svg viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M12 2.6l2.93 5.93 6.55.95-4.74 4.62 1.12 6.52L12 17.54l-5.86 3.08 1.12-6.52-4.74-4.62 6.55-.95L12 2.6z"/></svg>`;

const PASSED_SLICES_KEY = "patentbridge_passed_slices";
const SCORE_RING_R = 42;
const SCORE_RING_C = 2 * Math.PI * SCORE_RING_R;

let discoverState = { matches: [], index: 0, busy: false, hasMore: false, loadingMore: false };

function escapeHtml(s) {
  return String(s)
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function getPassedSliceKeys() {
  try {
    return JSON.parse(sessionStorage.getItem(PASSED_SLICES_KEY) || "[]");
  } catch {
    return [];
  }
}

function markSlicePassed(deckKey) {
  if (!deckKey) return;
  const keys = new Set(getPassedSliceKeys());
  keys.add(deckKey);
  sessionStorage.setItem(PASSED_SLICES_KEY, JSON.stringify([...keys]));
}

function filterDeckByLocalPasses(items) {
  const passed = new Set(getPassedSliceKeys());
  return (items || []).filter((item) => !passed.has(item.deck_key));
}

function orgHeroClass(orgType) {
  const key = (orgType || "").toLowerCase().replace(/\s/g, "");
  if (key.includes("university")) return "org-university";
  if (key.includes("startup")) return "org-startup";
  if (key.includes("corporate")) return "org-corporate";
  if (key.includes("research")) return "org-researchlab";
  return "org-default";
}

function avatarInitials(cp, revealed) {
  if (revealed && cp.name) {
    return cp.name
      .split(/\s+/)
      .slice(0, 2)
      .map((w) => w[0])
      .join("")
      .toUpperCase();
  }
  return ((cp.org_type || "O")[0] || "?").toUpperCase();
}

function orgDisplayName(cp, revealed) {
  if (revealed && cp.name) return cp.name;
  if ((cp.org_type || "").toLowerCase().includes("university")) return "University IP";
  if ((cp.org_type || "").toLowerCase().includes("startup")) return "Startup buyer";
  if ((cp.org_type || "").toLowerCase().includes("corporate")) return "Corporate buyer";
  return cp.org_type || "Patent partner";
}

function ratingForCard(m) {
  const pct = Math.max(20, Math.min(50, Math.round((m.score || 0) * 100)));
  return (4.5 + ((pct - 20) / 30) * 0.4).toFixed(1);
}

function renderStars(rating) {
  const filled = Math.round(Number(rating));
  return Array.from({ length: 5 }, (_, i) => `<span class="${i < filled ? "is-filled" : ""}">★</span>`).join("");
}

function intentLabel(intent) {
  const map = {
    sell: "Licensing IP",
    buy: "Acquiring IP",
    license: "Licensing in",
    collaborate: "Collaboration",
  };
  return map[intent] || intent || "Open";
}

function renderMatchScoreRing(pct, gradId = "discoverScoreGrad") {
  const clamped = Math.max(0, Math.min(100, pct));
  const offset = SCORE_RING_C * (1 - clamped / 100);
  return `
    <div class="discover-score-ring" aria-label="Match score ${clamped} percent" data-score="${clamped}">
      <svg class="discover-score-svg" viewBox="0 0 100 100" aria-hidden="true">
        <defs>
          <linearGradient id="${gradId}" x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stop-color="#2dd4bf"/>
            <stop offset="55%" stop-color="#5eead4"/>
            <stop offset="100%" stop-color="#a78bfa"/>
          </linearGradient>
        </defs>
        <circle class="discover-score-track" cx="50" cy="50" r="${SCORE_RING_R}" />
        <circle
          class="discover-score-fill"
          cx="50"
          cy="50"
          r="${SCORE_RING_R}"
          stroke="url(#${gradId})"
          stroke-dasharray="${SCORE_RING_C}"
          stroke-dashoffset="${offset}"
        />
      </svg>
      <div class="discover-score-label">
        <strong>${clamped}<span class="discover-score-pct">%</span></strong>
        <span>match</span>
      </div>
    </div>`;
}

function buildTagPills(m, cp, focusDomain) {
  const pills = [];
  if (focusDomain) {
    pills.push(`<span class="discover-pill discover-pill--primary">${escapeHtml(focusDomain)}</span>`);
  }
  const extras = (cp.primary_domains || cp.domains || []).filter((d) => d && d !== focusDomain).slice(0, 3);
  extras.forEach((d) => pills.push(`<span class="discover-pill">${escapeHtml(d)}</span>`));
  if (cp.extra_domain_count > 0) {
    pills.push(`<span class="discover-pill discover-pill--muted">+${cp.extra_domain_count} more</span>`);
  }
  return pills.length ? `<div class="discover-tags">${pills.join("")}</div>` : "";
}

function buildDiscoverCardInner(m) {
  const revealed = !!m.counterpart_revealed;
  const cp = m.counterpart_revealed || m.counterpart_profile || {};
  const focusDomain = m.focus_domain || cp.primary_domains?.[0] || "";
  const focusCount =
    typeof m.focus_patent_count === "number" ? m.focus_patent_count : cp.portfolio_size ?? 0;
  const pct = Math.max(20, Math.min(50, Math.round((m.score || 0) * 100)));
  const isBuyerLead = focusCount === 0 && ["buy", "license"].includes(cp.intent) && m.status === "exploring";
  const patentTitle = m.focus_title ? escapeHtml(m.focus_title) : "";
  const patentSummary = m.focus_summary ? escapeHtml(m.focus_summary) : "";
  const orgName = escapeHtml(orgDisplayName(cp, revealed));
  const patentId = escapeHtml(m.patent_no || (m.patent_id ? String(m.patent_id).slice(0, 8).toUpperCase() : cp.profile_code || "PB-DECK"));
  const rating = ratingForCard(m);
  const title = revealed
    ? patentTitle || escapeHtml(cp.name || cp.profile_code || "Partner")
    : isBuyerLead
      ? "Interested buyer"
      : patentTitle
      ? patentTitle
      : focusDomain
      ? escapeHtml(focusDomain)
      : "Anonymous portfolio";
  const subtitle = revealed
    ? `${escapeHtml(cp.name || cp.profile_code || "Partner")} · ${escapeHtml(focusDomain || "portfolio")}`
    : isBuyerLead
      ? `${escapeHtml(cp.org_type || "Organisation")} wants to acquire or license IP`
    : patentSummary
      ? patentSummary
      : `${escapeHtml(cp.org_type || "Organisation")} · ${focusCount} patent${focusCount === 1 ? "" : "s"} in match`;
  const breakdown =
    typeof window.renderAlgorithmBreakdown === "function"
      ? window.renderAlgorithmBreakdown(m.score_breakdown, m.score)
      : "";
  const canNegotiate = revealed && ["mutual", "negotiating"].includes(m.status);

  return `
    <div class="discover-swipe-fade discover-swipe-fade--pass" aria-hidden="true"></div>
    <div class="discover-swipe-fade discover-swipe-fade--like" aria-hidden="true"></div>
    <div class="discover-stamp pass">PASS</div>
    <div class="discover-stamp explore">LIKE</div>
    <div class="discover-premium-card">
      <div class="discover-premium-head">
        <div class="discover-avatar ${orgHeroClass(cp.org_type)}" aria-hidden="true">
          <span>${avatarInitials(cp, revealed)}</span>
        </div>
        <div class="discover-org-block">
          <div class="discover-org-line">
            <h3 class="discover-card-name">${orgName}</h3>
            <span class="discover-status"><span></span>${revealed ? "Unlocked" : "Available"}</span>
          </div>
          <p class="discover-patent-id">${patentId}</p>
        </div>
        <div class="discover-match-badge">${pct}%<span>match</span></div>
      </div>

      <div class="discover-premium-mid">
        <h4>${title}</h4>
        <p class="discover-card-bio">${subtitle}</p>
        ${buildTagPills(m, cp, focusDomain)}
      </div>

      <div class="discover-premium-foot">
        <div class="discover-stars" aria-label="Rating ${rating} out of 5">
          ${renderStars(rating)}
          <strong>${rating}</strong>
        </div>
        <span class="discover-foot-meta">${escapeHtml(intentLabel(cp.intent))}</span>
      </div>

      ${
        breakdown
          ? `<button type="button" class="discover-details-toggle" data-details-toggle>
               <span>Why this match?</span>
               <svg viewBox="0 0 24 24" width="14" height="14" fill="none" stroke="currentColor" stroke-width="2" aria-hidden="true"><path d="M6 9l6 6 6-6"/></svg>
             </button>
             <div class="discover-details-panel" data-details-panel hidden>${breakdown}</div>`
          : ""
      }
      ${
        canNegotiate
          ? `<div class="discover-deal-panel" data-deal-panel data-match-id="${escapeHtml(m.match_id || m.id)}">
              <div class="discover-deal-panel-head">
                <strong>Negotiation open</strong>
                <span>Send quote or lock the deal</span>
              </div>
              <input class="discover-deal-input" data-quote-amount type="number" min="0" step="0.01" placeholder="Quote amount (INR)" />
              <textarea class="discover-deal-textarea" data-quote-message rows="2" placeholder="Quote message, terms, or next step"></textarea>
              <div class="discover-deal-actions">
                <button type="button" class="discover-tool-btn" data-send-quote>Send quote</button>
                <button type="button" class="discover-tool-btn discover-tool-btn--primary" data-lock-deal>Lock deal</button>
              </div>
            </div>`
          : ""
      }
    </div>`;
}

function renderDiscoverCardHtml(m, layer) {
  const matchId = m.match_id || m.id;
  const entering = layer === "is-front" ? " is-entering" : "";
  return `<article class="discover-card ${layer}${entering}" data-match-id="${matchId}" data-focus-domain="${escapeHtml(m.focus_domain || "")}" role="button" tabindex="0" aria-label="Patent match card">${buildDiscoverCardInner(m)}</article>`;
}

function appendDiscoverDeckItems(items, meta = {}) {
  const incoming = filterDeckByLocalPasses(items || []);
  if (!incoming.length) {
    discoverState.hasMore = !!meta.deck_has_more;
    return;
  }
  const seen = new Set(discoverState.matches.map((m) => m.deck_key || `${m.match_id || m.id}:${m.patent_id || m.focus_domain || ""}`));
  const fresh = incoming.filter((m) => {
    const key = m.deck_key || `${m.match_id || m.id}:${m.patent_id || m.focus_domain || ""}`;
    if (seen.has(key)) return false;
    seen.add(key);
    return true;
  });
  discoverState.matches.push(...fresh);
  discoverState.hasMore = !!meta.deck_has_more;
  updateDiscoverDeckBadge(discoverState.matches.length, discoverState.index);
  if (discoverState.index >= discoverState.matches.length - fresh.length) {
    paintDiscoverCards();
  }
}

function updateDiscoverDeckBadge(count, index = 0) {
  const badge = document.getElementById("discoverDeckBadge");
  if (!badge) return;
  const remaining = Math.max(0, count - index);
  if (count <= 0) {
    badge.hidden = true;
    return;
  }
  badge.hidden = false;
  badge.textContent = `${remaining} in deck`;
}

function renderDiscoverSkeleton() {
  return `
    <div class="discover-shell discover-shell--loading" aria-busy="true" aria-label="Loading matches">
      <div class="discover-skeleton-card">
        <div class="discover-skeleton-hero"></div>
        <div class="discover-skeleton-body">
          <div class="discover-skeleton-line w40"></div>
          <div class="discover-skeleton-line w80"></div>
          <div class="discover-skeleton-line w60"></div>
          <div class="discover-skeleton-meta">
            <div class="discover-skeleton-chip"></div>
            <div class="discover-skeleton-chip"></div>
            <div class="discover-skeleton-chip"></div>
            <div class="discover-skeleton-chip"></div>
          </div>
        </div>
      </div>
      <p class="discover-loading-text">Finding portfolio matches…</p>
    </div>`;
}

function renderDiscoverDeck(matches, meta = {}) {
  const filtered = filterDeckByLocalPasses(matches);
  discoverState = {
    matches: [...filtered],
    index: 0,
    busy: false,
    hasMore: !!meta.deck_has_more,
    loadingMore: false,
  };
  updateDiscoverDeckBadge(filtered.length, 0);

  if (!matches.length) {
    return `
      <div class="discover-shell">
        <div class="discover-empty" role="status">
          <div class="discover-empty-visual" aria-hidden="true">
            <svg viewBox="0 0 80 80" width="80" height="80" fill="none">
              <circle cx="40" cy="40" r="36" stroke="currentColor" stroke-width="2" opacity="0.25"/>
              <path d="M28 40h24M40 28v24" stroke="currentColor" stroke-width="2.5" stroke-linecap="round" opacity="0.5"/>
            </svg>
          </div>
          <h3>No matches in your deck</h3>
          <p>Buyers should set focus domains in Account and refresh. Sellers should add/classify patents so their portfolio can appear as explore-or-miss cards.</p>
          <div class="discover-empty-actions">
            <button type="button" class="discover-tool-btn" data-goto-panel="patents">Patents setup</button>
            <button type="button" class="discover-tool-btn discover-tool-btn--primary" id="discoverEmptyRefresh">Refresh</button>
          </div>
        </div>
      </div>`;
  }

  const remaining = filtered.length;
  return `
    <div class="discover-shell">
      <header class="discover-header discover-header--compact">
        <span class="discover-queue-pill">${remaining} card${remaining === 1 ? "" : "s"} ready</span>
      </header>
      <div class="discover-deck-zone" id="discoverDeckZone"></div>
      <div class="discover-actions" role="group" aria-label="Card actions">
        <button type="button" class="discover-action-btn pass" id="discoverPassBtn" aria-label="Miss (left arrow)">
          ${ICON_PASS}
          <span class="discover-action-label">Miss</span>
        </button>
        <button type="button" class="discover-action-btn explore" id="discoverExploreBtn" aria-label="Like (right arrow)">
          ${ICON_HEART}
          <span class="discover-action-label">Like</span>
        </button>
        <button type="button" class="discover-action-btn super" id="discoverSuperBtn" aria-label="Super like">
          ${ICON_STAR}
          <span class="discover-action-label">Super</span>
        </button>
      </div>
      <div class="discover-hint-row" aria-hidden="true">
        <span>↔️ Swipe left or right</span>
      </div>
    </div>`;
}

function showSwipeToast(kind) {
  let el = document.getElementById("swipeToast");
  if (!el) {
    el = document.createElement("div");
    el.id = "swipeToast";
    el.className = "swipe-toast";
    el.setAttribute("role", "status");
    el.setAttribute("aria-live", "polite");
    document.body.appendChild(el);
  }
  el.className = `swipe-toast ${kind} is-visible`;
  el.textContent = kind === "super" ? "Super liked" : kind === "explore" ? "Liked" : "Passed";
  clearTimeout(el._hideTimer);
  el._hideTimer = setTimeout(() => el.classList.remove("is-visible"), 1500);
}

function showMutualCelebration(cp, matchId) {
  let overlay = document.getElementById("matchCelebration");
  if (!overlay) {
    overlay = document.createElement("div");
    overlay.id = "matchCelebration";
    overlay.className = "match-celebration";
    overlay.hidden = true;
    overlay.innerHTML = `
      <div class="match-celebration-card" role="dialog" aria-labelledby="matchCelebrationTitle">
        <div class="match-celebration-glow" aria-hidden="true"></div>
        <h2 id="matchCelebrationTitle">It's a match</h2>
        <p id="matchCelebrationText"></p>
        <div class="discover-deal-panel match-celebration-deal" data-deal-panel>
          <div class="discover-deal-panel-head">
            <strong>Start negotiation</strong>
            <span>Send quote or lock the deal</span>
          </div>
          <input class="discover-deal-input" data-quote-amount type="number" min="0" step="0.01" placeholder="Quote amount (INR)" />
          <textarea class="discover-deal-textarea" data-quote-message rows="2" placeholder="Quote message, terms, or next step"></textarea>
          <div class="discover-deal-actions">
            <button type="button" class="discover-tool-btn" id="matchCelebrationQuote">Send quote</button>
            <button type="button" class="discover-tool-btn discover-tool-btn--primary" id="matchCelebrationLock">Lock deal</button>
          </div>
        </div>
        <button type="button" class="btn btn-secondary" id="matchCelebrationClose">Not now</button>
      </div>`;
    document.body.appendChild(overlay);
    overlay.querySelector("#matchCelebrationClose").addEventListener("click", () => {
      overlay.hidden = true;
    });
    overlay.querySelector("#matchCelebrationQuote").addEventListener("click", async () => {
      try {
        await sendQuoteFromPanel(overlay.querySelector("[data-deal-panel]"));
      } catch (err) {
        toast(err.message, "error");
      }
    });
    overlay.querySelector("#matchCelebrationLock").addEventListener("click", async () => {
      try {
        await lockDealFromPanel(overlay.querySelector("[data-deal-panel]"));
        overlay.hidden = true;
      } catch (err) {
        toast(err.message, "error");
      }
    });
    overlay.addEventListener("click", (e) => {
      if (e.target === overlay) overlay.hidden = true;
    });
  }
  const name = cp?.name || cp?.profile_code || "your counterpart";
  overlay.querySelector("[data-deal-panel]").dataset.matchId = matchId || "";
  document.getElementById("matchCelebrationText").textContent =
    `You and ${name} both showed real interest. Identities are unlocked. You can send a quote now or lock the deal from this popup.`;
  overlay.hidden = false;
}

async function sendQuoteFromPanel(panel) {
  const matchId = panel?.dataset.matchId;
  if (!matchId) return;
  const amountRaw = panel.querySelector("[data-quote-amount]")?.value?.trim();
  const message = panel.querySelector("[data-quote-message]")?.value?.trim();
  if (!message) {
    toast("Write a quote message first", "error");
    return;
  }
  const body = { message };
  if (amountRaw) body.amount_inr = amountRaw;
  await api(`/me/matches/${matchId}/quote`, {
    method: "POST",
    body: JSON.stringify(body),
  });
  toast("Quote sent");
  panel.querySelector("[data-quote-message]").value = "";
}

async function lockDealFromPanel(panel) {
  const matchId = panel?.dataset.matchId;
  if (!matchId) return;
  const amountRaw = panel.querySelector("[data-quote-amount]")?.value?.trim();
  const message = panel.querySelector("[data-quote-message]")?.value?.trim();
  const body = {
    deal_type: "license",
    notes: message || "Deal locked from Discover negotiation.",
  };
  if (amountRaw) body.consideration_inr = amountRaw;
  await api(`/me/matches/${matchId}/lock-deal`, {
    method: "POST",
    body: JSON.stringify(body),
  });
  toast("Deal locked");
  if (typeof loadMatches === "function") loadMatches();
}

async function discoverAct(action) {
  if (discoverState.busy) return;
  const m = discoverState.matches[discoverState.index];
  if (!m) return;

  const card = document.querySelector(".discover-card.is-front");
  discoverState.busy = true;
  const isPositive = action === "explore" || action === "super";
  if (card) {
    card.dataset.dragDir = isPositive ? "right" : "left";
    card.classList.add(isPositive ? "swipe-out-right" : "swipe-out-left");
  }

  const deckKey = m.deck_key || `${m.match_id || m.id}:${m.focus_domain || ""}`;

  if (!isPositive) {
    markSlicePassed(deckKey);
    showSwipeToast("pass");
    await new Promise((r) => setTimeout(r, 180));
    discoverState.matches.splice(discoverState.index, 1);
    discoverState.busy = false;
    maybeLoadMoreDiscoverCards();
    paintDiscoverCards();
    if (!discoverState.matches.length && typeof loadMatches === "function") {
      loadMatches();
    }
    return;
  }

  try {
    const res = await matchAction(m.match_id || m.id, "explore", { silent: true });
    showSwipeToast(action === "super" ? "super" : "explore");
    if (res?.counterpart_revealed) {
      showMutualCelebration(res.counterpart_revealed, res.id);
    }
  } catch (err) {
    toast(err.message, "error");
    if (card) {
      card.classList.remove("swipe-out-left", "swipe-out-right");
      card.style.transform = "";
    }
    discoverState.busy = false;
    return;
  }

  await new Promise((r) => setTimeout(r, 180));
  discoverState.index += 1;
  discoverState.busy = false;
  maybeLoadMoreDiscoverCards();
  paintDiscoverCards();
  if (typeof loadMatches === "function" && discoverState.index >= discoverState.matches.length) {
    loadMatches();
  }
}

function maybeLoadMoreDiscoverCards() {
  const remaining = discoverState.matches.length - discoverState.index;
  if (remaining > 2 || discoverState.loadingMore || !discoverState.hasMore) return;
  if (typeof window.loadMoreDiscoverMatches !== "function") return;
  discoverState.loadingMore = true;
  window
    .loadMoreDiscoverMatches()
    .catch((err) => toast(err.message || "Could not load more cards", "error"))
    .finally(() => {
      discoverState.loadingMore = false;
    });
}

function paintDiscoverCards() {
  const zone = document.getElementById("discoverDeckZone");
  if (!zone) return;

  const { matches, index } = discoverState;
  updateDiscoverDeckBadge(matches.length, index);

  if (index >= matches.length) {
    zone.innerHTML = `
      <div class="discover-empty discover-empty--inline" role="status">
        <div class="discover-empty-visual" aria-hidden="true">✦</div>
        <h3>${discoverState.hasMore ? "Loading more cards" : "You're all caught up"}</h3>
        <p>${discoverState.hasMore ? "Fetching the next patent opportunities." : "Check back later or refresh for new patent cards."}</p>
      </div>`;
    const hint = document.querySelector(".discover-hint-row");
    if (hint) hint.classList.add("is-done");
    maybeLoadMoreDiscoverCards();
    return;
  }

  document.querySelector(".discover-hint-row")?.classList.remove("is-done");

  const front = matches[index];
  const back = matches[index + 1];
  zone.innerHTML =
    (matches[index + 2] ? renderDiscoverCardHtml(matches[index + 2], "is-third") : "") +
    (back ? renderDiscoverCardHtml(back, "is-back") : "") +
    renderDiscoverCardHtml(front, "is-front");

  const pill = document.querySelector(".discover-queue-pill");
  if (pill) pill.textContent = `${matches.length - index} card${matches.length - index === 1 ? "" : "s"} ready`;

  requestAnimationFrame(() => {
    zone.querySelector(".discover-card.is-front")?.classList.remove("is-entering");
  });

  bindDiscoverCard(zone.querySelector(".discover-card.is-front"));
  const toggle = zone.querySelector("[data-details-toggle]");
  const panel = zone.querySelector("[data-details-panel]");
  toggle?.addEventListener("click", (e) => {
    e.stopPropagation();
    if (!panel) return;
    const opening = panel.hasAttribute("hidden");
    if (opening) {
      panel.removeAttribute("hidden");
      panel.classList.add("is-open");
    } else {
      panel.setAttribute("hidden", "");
      panel.classList.remove("is-open");
    }
    toggle.setAttribute("aria-expanded", opening ? "true" : "false");
  });

  zone.querySelectorAll("[data-send-quote]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      try {
        await sendQuoteFromPanel(btn.closest("[data-deal-panel]"));
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });
  zone.querySelectorAll("[data-lock-deal]").forEach((btn) => {
    btn.addEventListener("click", async (e) => {
      e.stopPropagation();
      try {
        await lockDealFromPanel(btn.closest("[data-deal-panel]"));
      } catch (err) {
        toast(err.message, "error");
      }
    });
  });
}

function bindDiscoverCard(card) {
  if (!card) return;

  let startX = 0;
  let currentX = 0;
  let dragging = false;

  const onDown = (e) => {
    if (discoverState.busy) return;
    if (e.target.closest("button, input, textarea, select, [data-details-toggle]")) return;
    dragging = true;
    card.classList.add("is-dragging");
    startX = e.clientX ?? 0;
    currentX = startX;
    card.setPointerCapture?.(e.pointerId);
  };

  const onMove = (e) => {
    if (!dragging) return;
    currentX = e.clientX ?? currentX;
    const dx = currentX - startX;
    card.style.transform = `translateX(${dx}px) rotate(${dx * 0.05}deg)`;
    card.dataset.dragDir = dx > 56 ? "right" : dx < -56 ? "left" : "";
  };

  const onUp = () => {
    if (!dragging) return;
    dragging = false;
    const dx = currentX - startX;
    card.classList.remove("is-dragging");
    if (dx > 108) discoverAct("explore");
    else if (dx < -108) discoverAct("pass");
    else {
      card.style.transform = "";
      delete card.dataset.dragDir;
    }
  };

  card.onpointerdown = onDown;
  card.onpointermove = onMove;
  card.onpointerup = onUp;
  card.onpointercancel = onUp;
  card.onkeydown = (e) => {
    if (e.key === "ArrowLeft") {
      e.preventDefault();
      discoverAct("pass");
    }
    if (e.key === "ArrowRight") {
      e.preventDefault();
      discoverAct("explore");
    }
  };
}

function initDiscoverDeck() {
  document.querySelectorAll("[data-goto-panel]").forEach((btn) => {
    btn.addEventListener("click", () => {
      const panel = btn.dataset.gotoPanel;
      if (panel && typeof window.showPanel === "function") window.showPanel(panel);
    });
  });
  document.getElementById("discoverEmptyRefresh")?.addEventListener("click", () => {
    if (typeof loadMatches === "function") loadMatches();
  });
  paintDiscoverCards();
  const passBtn = document.getElementById("discoverPassBtn");
  const exploreBtn = document.getElementById("discoverExploreBtn");
  const superBtn = document.getElementById("discoverSuperBtn");
  if (passBtn) passBtn.onclick = () => discoverAct("pass");
  if (exploreBtn) exploreBtn.onclick = () => discoverAct("explore");
  if (superBtn) superBtn.onclick = () => discoverAct("super");
}

window.renderDiscoverDeck = renderDiscoverDeck;
window.appendDiscoverDeckItems = appendDiscoverDeckItems;
window.renderDiscoverSkeleton = renderDiscoverSkeleton;
window.initDiscoverDeck = initDiscoverDeck;
window.updateDiscoverDeckBadge = updateDiscoverDeckBadge;
