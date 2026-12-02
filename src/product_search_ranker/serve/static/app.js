const $ = (id) => document.getElementById(id);

async function getJSON(url) {
  const r = await fetch(url);
  if (!r.ok) {
    let detail = r.statusText;
    try { const body = await r.json(); if (typeof body.detail === "string") detail = body.detail; } catch (e) {}
    throw new Error(r.status + " " + detail);
  }
  return r.json();
}

function el(tag, text, cls) {
  const e = document.createElement(tag);
  e.textContent = text;
  if (cls) e.className = cls;
  return e;
}

function row(cells, tag) {
  const tr = document.createElement("tr");
  cells.forEach((c, i) => tr.append(el(tag || "td", c, i && !tag ? "num" : "")));
  return tr;
}

function fmt(x) { return x === null || x === undefined ? "-" : Number(x).toFixed(4); }

async function toggleWhy(btn, slot, query, locale, productId) {
  if (slot.firstChild) { slot.replaceChildren(); btn.setAttribute("aria-expanded", "false"); return; }
  try {
    const why = await getJSON("/explain?q=" + encodeURIComponent(query) +
      "&locale=" + encodeURIComponent(locale) + "&product_id=" + encodeURIComponent(productId));
    const names = Object.keys(why.contributions)
      .sort((a, b) => Math.abs(why.contributions[b]) - Math.abs(why.contributions[a]));
    const table = document.createElement("table");
    table.append(row(["feature", "contribution", "value"], "th"));
    names.forEach((n) => table.append(row([n, fmt(why.contributions[n]), fmt(why.values[n])])));
    table.append(row(["bias", fmt(why.bias), ""]));
    slot.replaceChildren(table);
    btn.setAttribute("aria-expanded", "true");
    $("error").textContent = "";
  } catch (e) {
    $("error").textContent = "Explain failed: " + e.message;
  }
}

$("form").addEventListener("submit", async (ev) => {
  ev.preventDefault();
  const query = $("q").value.trim();
  const locale = $("locale").value;
  $("error").textContent = "";
  $("results").replaceChildren();
  if (!query) return;
  try {
    const data = await getJSON("/search?q=" + encodeURIComponent(query) +
      "&locale=" + encodeURIComponent(locale) + "&k=10");
    if (!data.results.length) { $("error").textContent = "No results."; return; }
    data.results.forEach((h) => {
      const li = document.createElement("li");
      li.append(el("strong", h.title || h.product_id));
      li.append(el("div", "rank " + h.rank + " | brand: " + (h.brand || "-") +
        " | score: " + h.score.toFixed(4), "meta"));
      const btn = el("button", "why");
      btn.type = "button";
      btn.setAttribute("aria-expanded", "false");
      const slot = document.createElement("div");
      btn.addEventListener("click", () => toggleWhy(btn, slot, query, locale, h.product_id));
      li.append(btn, slot);
      $("results").append(li);
    });
  } catch (e) {
    $("error").textContent = "Search failed: " + e.message;
  }
});

document.querySelectorAll(".examples button").forEach((b) => b.addEventListener("click", () => {
  $("q").value = b.dataset.q;
  $("locale").value = b.dataset.locale;
  $("form").requestSubmit();
}));
