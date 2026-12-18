"use strict";
const $ = (id) => document.getElementById(id);
const icons = {
  arrow: "M5 19 19 5M6 5h13v13",
  save: "M5 3h14v18l-7-5-7 5z",
  code: "m7 7-5 5 5 5m10-10 5 5-5 5M14 4l-4 16",
  send: "M12 20V4m-7 7 7-7 7 7",
  close: "M5 5l14 14M5 19 19 5",
  chat: "M3 3h18v14H10l-6 5v-5H3zM8 8h8m-8 4h5",
  reset: "M3 10a9 9 0 1 1 1 7M3 4v6h6",
  right: "M3 12h18m-7-7 7 7-7 7",
};
function icon(name, size = 17) {
  return (
    '<svg aria-hidden="true" width="' +
    size +
    '" height="' +
    size +
    '" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="' +
    icons[name] +
    '"/></svg>'
  );
}
document
  .querySelectorAll("[data-icon]")
  .forEach(
    (i) =>
      (i.innerHTML = icon(i.dataset.icon, i.dataset.icon === "chat" ? 24 : 17)),
  );
function esc(s) {
  return String(s)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#39;");
}
async function request(path, body) {
  const r = await fetch(
    path,
    body
      ? {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        }
      : {},
  );
  if (!r.ok) throw new Error("Request failed");
  return r.json();
}
const date = (s) =>
  new Date(s.slice(0, 10) + "T12:00:00Z").toLocaleDateString("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  });
const tones = ["positive", "negative", "mixed", "neutral"];
const tag = (t) => '<span class="tag ' + esc(t) + '">' + esc(t) + "</span>";
const main = $("content");
let data,
  stories,
  lead,
  page = "briefing",
  selected = "",
  tone = "",
  query = "",
  pair = [],
  saved = new Set(),
  session;
try {
  saved = new Set(JSON.parse(localStorage.getItem("wire-saved") || "[]"));
} catch {}
function prepare(d) {
  data = d;
  stories = Object.entries(d.events)
    .flatMap(([ticker, events]) =>
      events.map((e) => {
        const refs = e.article_ids.map((id) => ({
          ...d.sources[id],
          ...d.evidence[ticker].find((a) => a.article_id === id),
        }));
        const last = refs.at(-1);
        const shared =
          last.headline.includes(",") &&
          Object.values(d.evidence).filter((rows) =>
            rows.some((a) => a.article_id === last.article_id),
          ).length > 1;
        const title =
          e.event_type === "recall" &&
          e.value &&
          refs.some((a) => /scooter/i.test(a.quote))
            ? d.companies[ticker] +
              " recalls " +
              e.value.toLocaleString("en-US") +
              " scooters"
            : shared || last.headline === "Reader submission"
              ? last.quote.replace(/^Separately, /, "").replace(/\.$/, "")
              : refs.length > 1 && /wire copy/i.test(last.headline)
                ? refs[0].headline
                : last.headline;
        return {
          ...e,
          ticker,
          refs,
          title,
          id: ticker + "-" + e.article_ids[0],
          tone: last.sentiment,
          updated: last.published_at,
        };
      }),
    )
    .sort((a, b) => b.updated.localeCompare(a.updated));
  lead =
    stories.find(
      (s) => s.event_type === "recall" && /scooter/i.test(s.title),
    ) || stories[0];
  pair = [
    lead.ticker,
    ...Object.keys(d.companies).filter((t) => t !== lead.ticker),
  ].slice(0, 2);
  $("date").textContent = "Fictional feed · " + date(stories[0].updated);
  pulse();
  route();
  fresh();
}
function options(active, all = false) {
  return (
    (all ? '<option value="">All companies</option>' : "") +
    Object.entries(data.companies)
      .map(
        ([t, n]) =>
          '<option value="' +
          esc(t) +
          '" ' +
          (t === active ? "selected" : "") +
          ">" +
          esc(n) +
          "</option>",
      )
      .join("")
  );
}
function saveButton(s) {
  return (
    '<button class="icon ' +
    (saved.has(s.id) ? "on" : "") +
    '" aria-label="Save ' +
    esc(s.title) +
    '" aria-pressed="' +
    saved.has(s.id) +
    '" data-save="' +
    esc(s.id) +
    '">' +
    icon("save", 20) +
    "</button>"
  );
}
function row(s) {
  const name = data.companies[s.ticker];
  return (
    '<article class="row"><div class="mark ' +
    esc(s.ticker) +
    '">' +
    esc(
      name
        .split(" ")
        .map((w) => w[0])
        .join(""),
    ) +
    '</div><div><div class="meta"><button class="ticker" data-company="' +
    esc(s.ticker) +
    '">' +
    esc(s.ticker) +
    "</button> · " +
    date(s.updated) +
    " " +
    tag(s.tone) +
    '</div><h3><button data-story="' +
    esc(s.id) +
    '">' +
    esc(s.title) +
    '</button></h3><div class="byline">' +
    esc(s.event_type.replaceAll("_", " ")) +
    " · " +
    esc(s.status) +
    '<button data-story="' +
    esc(s.id) +
    '">' +
    s.refs.length +
    " source" +
    (s.refs.length === 1 ? "" : "s") +
    " ↗</button></div></div>" +
    saveButton(s) +
    "</article>"
  );
}
function feature() {
  return (
    '<article class="lead"><div><div class="meta"><span class="eyebrow">In focus</span> / ' +
    esc(lead.ticker) +
    " / " +
    date(lead.updated) +
    '</div><h1><button data-story="' +
    esc(lead.id) +
    '">' +
    esc(lead.title) +
    "</button></h1><p>" +
    esc(lead.refs.at(-1).quote) +
    '</p><div class="tools"><button class="primary" data-story="' +
    esc(lead.id) +
    '">Read the story ' +
    icon("right") +
    "</button>" +
    saveButton(lead) +
    '</div></div><button class="art" aria-label="Read the featured story" data-story="' +
    esc(lead.id) +
    '"><img src="/scooter.svg" alt="Vintage green scooter on a mountain road at sunset"></button></article>'
  );
}
function route() {
  if (!data) return;
  if (location.hash === "#desk") {
    if (!$("rows")) render();
    $("desk").scrollIntoView();
    $("question").focus();
    return;
  }
  const [section, t] = location.hash.slice(1).split("/");
  page = ["companies", "compare", "saved"].includes(section)
    ? section
    : "briefing";
  selected = data.companies[t] ? t : "";
  if (page === "companies" && !selected) selected = lead.ticker;
  tone = "";
  query = "";
  render();
  window.scrollTo(0, 0);
}
function render() {
  $("count").textContent = saved.size || "";
  document
    .querySelectorAll("nav a")
    .forEach((a) => a.classList.toggle("active", a.hash === "#" + page));
  if (page === "compare") {
    main.innerHTML =
      '<h1>Compare companies</h1><p class="intro">Compare recent events and the tone of each company’s coverage.</p><div class="duo">' +
      pair
        .map(
          (t, i) =>
            '<div><select aria-label="Company ' +
            (i + 1) +
            '" id="pair' +
            i +
            '">' +
            options(t) +
            "</select>" +
            bar(stories.filter((s) => s.ticker === t)) +
            stories
              .filter((s) => s.ticker === t)
              .map(row)
              .join("") +
            "</div>",
        )
        .join("") +
      "</div>";
    pair.forEach(
      (t, i) =>
        ($("pair" + i).onchange = (e) => {
          if (e.target.value === pair[1 - i]) pair[1 - i] = t;
          pair[i] = e.target.value;
          render();
        }),
    );
    return;
  }
  const briefing = page === "briefing";
  main.innerHTML =
    (briefing
      ? '<div id="focus">' + feature() + "</div>"
      : "<h1>" +
        esc(page === "companies" ? data.companies[selected] : "Saved stories") +
        '</h1><p class="intro">' +
        (page === "companies"
          ? "Company timeline and source evidence."
          : "Bookmarks are stored in this browser.") +
        "</p>") +
    '<div class="hrow"><h2>' +
    (briefing ? "Latest news" : "Timeline") +
    '</h2><select aria-label="Filter company" id="company">' +
    options(selected, page !== "companies") +
    "</select></div>" +
    '<div class="tools"><input type="search" aria-label="Search stories" id="search" placeholder="Search stories…" value="' +
    esc(query) +
    '"><select id="tone" aria-label="Filter sentiment"><option value="">All sentiment</option>' +
    tones
      .map(
        (t) =>
          '<option value="' +
          t +
          '">' +
          t[0].toUpperCase() +
          t.slice(1) +
          "</option>",
      )
      .join("") +
    '</select></div><div id="rows"></div>';
  $("tone").value = tone;
  $("company").onchange = (e) => {
    if (page === "companies") location.hash = "companies/" + e.target.value;
    else {
      selected = e.target.value;
      list();
    }
  };
  $("tone").onchange = (e) => {
    tone = e.target.value;
    list();
  };
  $("search").oninput = (e) => {
    query = e.target.value;
    list();
  };
  list();
}
function list() {
  const featured = page === "briefing" && !selected && !tone && !query;
  if ($("focus")) $("focus").hidden = !featured;
  const rows = stories.filter(
    (s) =>
      (page !== "saved" || saved.has(s.id)) &&
      (!featured || s !== lead) &&
      (!selected || s.ticker === selected) &&
      (!tone || s.tone === tone) &&
      [
        s.title,
        s.ticker,
        data.companies[s.ticker],
        s.event_type,
        ...s.refs.map((a) => a.quote),
      ]
        .join(" ")
        .toLowerCase()
        .includes(query.toLowerCase().trim()),
  );
  $("rows").innerHTML =
    rows.map(row).join("") ||
    '<p class="intro">' +
      (page === "saved" && !saved.size
        ? "Use the bookmark beside a story to save it here."
        : "No matching stories. Try another company or filter.") +
      "</p>";
}
function bar(rows) {
  const counts = tones.map((t) => rows.filter((s) => s.tone === t).length);
  return (
    '<div class="bar" aria-hidden="true">' +
    counts
      .map((n, i) =>
        n
          ? '<span class="' + tones[i] + '" data-count="' + n + '"></span>'
          : "",
      )
      .join("") +
    '</div><div class="legend">' +
    tones
      .map(
        (t, i) =>
          '<button data-filter="' +
          t +
          '"><span class="key ' +
          t +
          '"></span>' +
          t[0].toUpperCase() +
          t.slice(1) +
          "<b>" +
          counts[i] +
          "</b></button>",
      )
      .join("") +
    "</div>"
  );
}
function pulse() {
  $("pulse").innerHTML =
    '<div class="line"><h2>Market sentiment</h2><span class="caption">' +
    stories.length +
    " events</span></div>" +
    bar(stories) +
    "<small>Based on the latest report for each event. Select a tone to filter the briefing.</small>";
}
function bars() {
  document
    .querySelectorAll("[data-count]")
    .forEach((el) => (el.style.flexGrow = el.dataset.count));
}
function modal(html) {
  $("detail").innerHTML = html;
  $("modal").showModal();
  $("modal").scrollTop = 0;
}
function story(s) {
  modal(
    '<div class="meta">' +
      esc(data.companies[s.ticker]) +
      " / " +
      esc(s.status) +
      " " +
      tag(s.tone) +
      "</div><h2>" +
      esc(s.title) +
      "</h2><p>First reported " +
      date(s.date) +
      " · " +
      s.refs.length +
      " source report" +
      (s.refs.length === 1 ? "" : "s") +
      "</p>" +
      s.refs
        .slice()
        .reverse()
        .map(
          (a) =>
            '<div class="quote"><div class="meta">' +
            esc(a.source) +
            " · " +
            date(a.published_at) +
            " · " +
            esc(a.article_id) +
            " " +
            tag(a.sentiment) +
            "</div><blockquote>“" +
            esc(a.quote) +
            "”</blockquote></div>",
        )
        .join("") +
      '<button class="primary" data-company="' +
      esc(s.ticker) +
      '">Company timeline ' +
      icon("right") +
      "</button>",
  );
}
document.addEventListener("click", (e) => {
  const btn = e.target.closest("button");
  if (!btn) return;
  const d = btn.dataset;
  if (d.story) story(stories.find((s) => s.id === d.story));
  if (d.save) {
    if (saved.has(d.save)) saved.delete(d.save);
    else saved.add(d.save);
    try {
      localStorage.setItem("wire-saved", JSON.stringify([...saved]));
    } catch {}
    render();
  }
  if (d.company) {
    $("modal").close();
    location.hash = "companies/" + d.company;
  }
  if (d.filter) {
    history.replaceState(null, "", "#briefing");
    page = "briefing";
    selected = "";
    query = "";
    tone = d.filter;
    render();
    main.scrollIntoView();
  }
  if (d.prompt) ask(d.prompt);
});
$("close").onclick = () => $("modal").close();
window.addEventListener("hashchange", route);
new MutationObserver(bars).observe(document.body, {
  subtree: true,
  childList: true,
});
function fresh() {
  session = crypto.randomUUID();
  $("messages").innerHTML =
    "<p>Ask about company news, check sentiment or compare two firms.</p>" +
    [
      "What happened to Kovrin?",
      "Is Nimbus Grid news positive?",
      "Compare Orlen and Sahyadri",
    ]
      .map(
        (q) =>
          '<button class="suggestion" data-prompt="' +
          q +
          '">' +
          q +
          icon("arrow", 15) +
          "</button>",
      )
      .join("");
  $("question").value = "";
  $("ask").querySelector("button").disabled = false;
}
async function ask(q) {
  const box = $("messages"),
    send = $("ask").querySelector("button"),
    id = session;
  if (!q.trim() || send.disabled || !data) return;
  send.disabled = true;
  $("question").value = "";
  if (box.querySelector(".suggestion")) box.replaceChildren();
  box.insertAdjacentHTML(
    "beforeend",
    '<div class="msg you">' +
      esc(q) +
      '</div><div class="msg">Reading the feed…</div>',
  );
  const reply = box.lastElementChild;
  box.scrollTop = box.scrollHeight;
  try {
    const r = await request("/chat", { session_id: id, message: q });
    if (id !== session) return;
    reply.textContent = r.reply
      .replace(/(\w+:) (?=\d{4}-\d\d-\d\d)/g, "$1\n")
      .replace(/\. (?=\d{4}-\d\d-\d\d)/g, ".\n\n")
      .replace(/\n(?=[A-Z]+:)/g, "\n\n");
    const sources = document.createElement("div");
    sources.className = "sources";
    reply.append(sources);
    if (r.intent === "clarify")
      r.tickers.forEach((t) => {
        const b = document.createElement("button");
        b.textContent = data.companies[t];
        b.dataset.prompt = t;
        sources.append(b);
      });
    for (const s of stories.filter(
      (s) =>
        r.tickers.includes(s.ticker) &&
        s.article_ids.some((i) => r.article_ids.includes(i)),
    )) {
      const b = document.createElement("button");
      b.textContent = s.ticker + " · " + s.event_type.replaceAll("_", " ");
      b.dataset.story = s.id;
      sources.append(b);
    }
  } catch {
    reply.textContent = "Could not reach the desk. Try again.";
  } finally {
    if (id === session) {
      send.disabled = false;
      box.scrollTop = reply.offsetTop - box.offsetTop;
    }
  }
}
$("reset").onclick = fresh;
$("ask").onsubmit = (e) => {
  e.preventDefault();
  ask($("question").value);
};
$("question").onkeydown = (e) => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    ask(e.target.value);
  }
};
$("api").onclick = () => {
  modal(
    '<h2>API explorer</h2><p>Run a request against the public demo. Ingestion, reset and deletion are disabled here.</p><div class="tools"><select id="endpoint" aria-label="API endpoint"><option>/health</option><option>/companies/KOVM/timeline</option><option>/companies/NIMG/sentiment</option><option>/chat</option><option>/api</option></select><button class="primary" id="run">Run request</button></div><pre id="payload"></pre><pre id="output">Choose an endpoint above.</pre>',
  );
  const body = {
    message: "What happened to Kovrin?",
    session_id: crypto.randomUUID(),
  };
  $("endpoint").onchange = () => {
    $("payload").textContent =
      $("endpoint").value === "/chat"
        ? "POST " + JSON.stringify(body, null, 2)
        : "GET " + $("endpoint").value;
  };
  $("endpoint").onchange();
  $("run").onclick = async () => {
    const path = $("endpoint").value,
      output = $("output");
    output.textContent = "Loading…";
    try {
      output.textContent = JSON.stringify(
        await request(path, path === "/chat" ? body : null),
        null,
        2,
      );
    } catch {
      output.textContent = "Request failed. Try again.";
    }
  };
};
request("/briefing")
  .then(prepare)
  .catch(() => {
    main.textContent = "The feed could not load. Refresh to retry.";
  });
