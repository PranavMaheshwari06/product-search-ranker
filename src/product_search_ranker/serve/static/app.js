"use strict";
// All data from the API goes into the page through textContent or CSSOM properties, never as HTML.
const $ = (id) => document.getElementById(id);
const reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
const LABELS = {
  bm25_all: "Keyword match, whole listing", bm25_title: "Keyword match, title",
  bm25_bullets: "Keyword match, bullet points", bm25_brand: "Keyword match, brand",
  bm25_desc: "Keyword match, description", bm25_rank: "Keyword rank",
  dense_cos: "Meaning similarity", dense_rank: "Meaning rank", rrf_score: "Fused rank",
  title_jaccard: "Word overlap with title", query_tokens_in_title: "Query words in the title",
  brand_in_query: "Brand named in query", color_in_query: "Colour named in query",
  number_match: "Numbers match", title_len: "Title length", has_description: "Has a description",
  bullet_len: "Length of bullet points", query_len: "Query length",
  n_candidates: "Number of candidates", locale_es: "Spanish catalogue",
};
const view = { locale: "us", cloud: [], query: null, hits: [], since: 0, spin: !reduce, angle: 0.6, dirty: true };
let seq = 0; // a newer search makes older answers stale
let last = { q: "thick socks", locale: "us" }; // what "Try again" repeats

class HttpError extends Error {
  constructor(status) { super("HTTP " + status); this.status = status; }
}

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) throw new HttpError(r.status);
  return r.json();
}

function el(tag, cls, text) {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text !== undefined) e.textContent = text;
  return e;
}

function show(state, message) {
  for (const id of ["loading", "empty", "error"]) $(id).hidden = id !== state;
  $("announce").textContent = message || "";
}

function errorText(e) {
  if (e.status === 429) return "The demo is paused by its cost limit (the server answered 429). It stays paused until it is restored by hand.";
  if (e.status === 503) return "The search index did not load (the server answered 503). Try again in a minute.";
  if (e.status) return "The server answered " + e.status + ". Try again in a minute.";
  return "The request did not reach the server. Check the connection and try again.";
}

function setLocale(locale) {
  view.locale = locale;
  document.querySelectorAll(".seg[data-locale]").forEach((b) =>
    b.setAttribute("aria-pressed", String(b.dataset.locale === locale)));
}

async function search(q, locale) {
  const mine = ++seq;
  last = { q, locale };
  $("q").value = q;
  setLocale(locale);
  document.querySelectorAll(".chip").forEach((c) => {
    const on = c.dataset.q === q && c.dataset.locale === locale;
    c.classList.toggle("on", on);
    if (on) c.setAttribute("aria-current", "true"); else c.removeAttribute("aria-current");
  });
  $("heading").textContent = "Results";
  $("results").replaceChildren();
  show(null);
  const slow = setTimeout(() => { if (mine === seq) show("loading", "Loading results"); }, 400);
  let data;
  try {
    data = await getJSON("/search?q=" + encodeURIComponent(q) + "&locale=" + locale + "&k=10");
  } catch (e) {
    if (mine !== seq) return;
    $("error-text").textContent = errorText(e);
    show("error"); // role=alert announces it
    view.query = null; view.hits = []; view.dirty = true;
    return;
  } finally {
    clearTimeout(slow);
  }
  if (mine !== seq) return;
  const heading = data.results.length ? "Top " + data.results.length + " for “" + data.query + "”" : "Results";
  show(data.results.length ? null : "empty", data.results.length ? heading : "No results for this search");
  $("heading").textContent = heading;
  view.query = data.query_xyz; view.hits = data.results; view.since = performance.now(); view.dirty = true;
  data.results.forEach((h, n) => $("results").append(hitRow(h, n, data.query, locale)));
  const first = $("results").querySelector(".why");
  if (first) first.click();
}

function hitRow(h, n, q, locale) {
  const li = el("li", n === 0 ? "hit first" : "hit");
  li.style.animationDelay = (n * 0.06).toFixed(2) + "s";
  li.append(el("span", "num", String(h.rank)));
  const body = el("div");
  const title = el("p", "title", h.title || h.product_id);
  title.id = "t-" + n;
  body.append(title);
  body.append(el("p", "meta", [h.brand, h.color].filter(Boolean).join(" · ") || "No brand listed"));
  const path = el("p", "path mono");
  path.append(
    el("span", "kw", h.bm25_rank ? "keywords #" + h.bm25_rank : "keywords: no match"),
    el("span", "mn", "meaning #" + h.dense_rank),
    el("span", "rk", "ranked #" + h.rank + " · " + h.score.toFixed(3)),
  );
  body.append(path);
  const btn = el("button", "why", "Why here?");
  btn.type = "button";
  btn.setAttribute("aria-expanded", "false");
  btn.setAttribute("aria-describedby", title.id);
  btn.addEventListener("click", () => toggleWhy(li, btn, q, locale, h.product_id));
  li.append(body, btn);
  return li;
}

function closePanel(li) {
  li.querySelector(".panel")?.remove();
  const b = li.querySelector(".why");
  b.setAttribute("aria-expanded", "false");
  b.textContent = "Why here?";
}

async function toggleWhy(li, btn, q, locale, productId) {
  const open = btn.getAttribute("aria-expanded") === "true";
  document.querySelectorAll("#results .hit").forEach(closePanel);
  if (open) return;
  btn.setAttribute("aria-expanded", "true");
  btn.textContent = "Hide reasons";
  const panel = el("div", "panel");
  li.append(panel);
  try {
    const why = await getJSON("/explain?q=" + encodeURIComponent(q) + "&locale=" + locale +
      "&product_id=" + encodeURIComponent(productId));
    const top = Object.entries(why.contributions)
      .sort((a, b) => Math.abs(b[1]) - Math.abs(a[1])).slice(0, 5);
    const max = Math.max(...top.map((x) => Math.abs(x[1])), 1e-9);
    for (const [name, v] of top) {
      const row = el("div", "f");
      const track = el("span", "track");
      track.setAttribute("aria-hidden", "true");
      const fill = el("span", v >= 0 ? "fill up" : "fill down");
      const width = (Math.abs(v) / max) * 50;
      fill.style.width = width + "%";
      fill.style.left = (v >= 0 ? 50 : 50 - width) + "%";
      track.append(fill);
      row.append(el("span", "", LABELS[name] || name), track,
        el("span", "mono", (v >= 0 ? "+" : "−") + Math.abs(v).toFixed(3)));
      panel.append(row);
    }
    panel.append(el("p", "note", "The five factors that moved this score most. Plus pushes it up, minus pulls it down."));
  } catch (e) {
    panel.append(el("p", "note", "Reasons are unavailable: " + errorText(e)));
  }
}

// Static sections: bar widths and the confidence-interval plot, from the numbers in the page.
function drawStatic() {
  document.querySelectorAll(".meter i").forEach((i) => { i.style.width = Number(i.dataset.share) * 100 + "%"; });
  const rows = [...document.querySelectorAll(".ci-row")];
  const lo = Math.floor(Math.min(...rows.map((r) => Number(r.dataset.lo))) * 50) / 50;
  const hi = Math.ceil(Math.max(...rows.map((r) => Number(r.dataset.hi))) * 50) / 50;
  const pct = (v) => ((v - lo) / (hi - lo)) * 100 + "%";
  for (const r of rows) {
    const ci = r.querySelector(".ci");
    ci.style.left = pct(Number(r.dataset.lo));
    ci.style.width = ((Number(r.dataset.hi) - Number(r.dataset.lo)) / (hi - lo)) * 100 + "%";
    r.querySelector(".dot").style.left = pct(Number(r.dataset.v));
  }
  for (let v = lo; v <= hi + 1e-9; v += 0.02) $("axis").append(el("span", "", v.toFixed(2)));
}

// The background cloud: points from /cloud, the query and results from /search, on a 2D canvas.
function startCloud() {
  const c = $("cloud");
  let drag = null;
  c.addEventListener("pointerdown", (e) => { drag = e.clientX; c.setPointerCapture(e.pointerId); });
  c.addEventListener("pointermove", (e) => {
    if (drag === null) return;
    view.angle += (e.clientX - drag) * 0.008; drag = e.clientX; view.dirty = true;
  });
  const up = () => { drag = null; };
  c.addEventListener("pointerup", up);
  c.addEventListener("pointercancel", up);
  let last = performance.now();
  const tick = (now) => {
    if (view.spin && drag === null) { view.angle += Math.min(now - last, 50) * 0.00012; view.dirty = true; }
    const easing = view.query && !reduce && now - view.since < 900;
    last = now;
    if (view.dirty || easing) draw(c, now);
    view.dirty = false;
    requestAnimationFrame(tick);
  };
  requestAnimationFrame(tick);
  window.addEventListener("resize", () => { view.dirty = true; });
}

function draw(c, now) {
  const w = c.clientWidth, h = c.clientHeight;
  if (!w || !h || c.getBoundingClientRect().bottom < 0) return;
  const dpr = Math.min(window.devicePixelRatio || 1, 2);
  if (c.width !== Math.round(w * dpr)) { c.width = Math.round(w * dpr); c.height = Math.round(h * dpr); }
  const g = c.getContext("2d");
  g.setTransform(dpr, 0, 0, dpr, 0, 0);
  g.clearRect(0, 0, w, h);
  const narrow = w < 760;
  const cx = narrow ? w / 2 : w * 0.72, cy = narrow ? 130 : h / 2;
  const size = (narrow ? w * 0.42 : Math.min(w * 0.3, h * 0.6)) * 0.9;
  const cos = Math.cos(view.angle), sin = Math.sin(view.angle);
  const clamp = (v) => Math.max(-1.2, Math.min(1.2, v)); // a query can land outside the products
  const project = (q) => {
    const p = q.map(clamp);
    const x = p[0] * cos - p[2] * sin, z = p[0] * sin + p[2] * cos;
    const k = 2.6 / (2.6 + z);
    return [cx + x * size * k, cy + p[1] * size * k, k, z];
  };
  for (const p of view.cloud) {
    const s = project(p);
    g.fillStyle = "rgba(88,182,255," + Math.max(0.12, 0.45 - s[3] * 0.3) + ")";
    g.beginPath(); g.arc(s[0], s[1], 1.6 * s[2], 0, 6.2832); g.fill();
  }
  if (!view.query) return;
  const t = reduce ? 1 : Math.min((now - view.since) / 900, 1);
  const ease = 1 - Math.pow(1 - t, 3);
  const o = project(view.query);
  g.font = "500 12px ui-monospace, monospace";
  view.hits.forEach((r, n) => {
    const s = project(r.xyz);
    const x = o[0] + (s[0] - o[0]) * ease, y = o[1] + (s[1] - o[1]) * ease;
    g.strokeStyle = "rgba(200,242,92,.28)";
    g.beginPath(); g.moveTo(o[0], o[1]); g.lineTo(x, y); g.stroke();
    g.fillStyle = "#c8f25c";
    g.beginPath(); g.arc(x, y, (n === 0 ? 6 : 3.5) * s[2], 0, 6.2832); g.fill();
    if (n < 3) g.fillText(String(n + 1), x + 8, y - 6);
  });
  g.strokeStyle = "#eaf1f4"; g.lineWidth = 2;
  g.beginPath(); g.arc(o[0], o[1], 8 * o[2], 0, 6.2832); g.stroke();
  g.lineWidth = 1;
}

$("form").addEventListener("submit", (ev) => {
  ev.preventDefault();
  const q = $("q").value.trim();
  if (q) search(q, view.locale);
});
document.querySelectorAll(".chip").forEach((b) =>
  b.addEventListener("click", () => search(b.dataset.q, b.dataset.locale)));
document.querySelectorAll(".seg[data-locale]").forEach((b) => b.addEventListener("click", () => {
  const q = $("q").value.trim();
  if (q) search(q, b.dataset.locale); else setLocale(b.dataset.locale);
}));
// The clicked button hides with its box, so focus moves to the results heading.
$("retry").addEventListener("click", () => { search(last.q, last.locale); $("heading").focus(); });
$("show-example").addEventListener("click", () => { search("thick socks", "us"); $("heading").focus(); });
$("spin").addEventListener("click", () => {
  view.spin = !view.spin;
  $("spin").textContent = view.spin ? "Pause motion" : "Resume motion";
});
if (reduce) $("spin").textContent = "Resume motion";

drawStatic();
startCloud();
getJSON("/cloud").then((d) => { view.cloud = d.points; view.dirty = true; }).catch(() => {}); // decoration only
search("thick socks", "us");
