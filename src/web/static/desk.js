// The Prime Minister's desk: say what you want, look ahead, decide, and see what it did.
// Loaded after office.js, whose helpers (el, icon, dialog, modal, pages, go, setBusy) it uses.
const desk = { month: -1, draft: null, draftId: "", route: "", vision: null, answering: false, open: "", metric: {}, ai: null };
const BLUE = "#1f6fb2", RUST = "#b4532a", GRAY = "#7d8a86";
const esc = (value) => escapeHtml(String(value ?? ""));
const FRENCH = document.documentElement.lang === "fr";
const EXAMPLES = FRENCH ? [
  "Plafonner la hausse des loyers à 2 %",
  "Porter le SMIC à 1 950 €",
  "Taxer les banques pour embaucher des infirmières",
  "Rétablir l’ISF",
] : [
  "Freeze rents in big cities",
  "Raise the minimum wage to €1,250",
  "Tax the banks to hire more nurses",
  "Build 50,000 public homes",
  "Bajar el IRPF un punto",
  "Bring back nuclear power",
];

pages.desk = ["Your desk", "Say what you want to do, weigh where it may lead, and live with it."];

el("exec-panel-briefing").insertAdjacentHTML("beforebegin", `
<div class="executive-tab-panel desk" id="exec-panel-desk">
  <div id="desk-presidency"></div>
  <div id="desk-programme"></div>
  <div id="desk-news"></div>
  <div id="desk-crisis"></div>
  <section class="exec-card composer" aria-labelledby="composer-title">
    <div class="row-title"><h2 id="composer-title">What do you want to do?</h2><button id="ai-pill" type="button"></button></div>
    <p id="composer-hint"></p>
    <form id="composer">
      <textarea id="composer-text" rows="3" maxlength="1200" aria-labelledby="composer-title" placeholder="Write it as you would say it to your chief of staff. For example: “Raise the minimum wage by €80 and make the banks pay for it.”"></textarea>
      <div class="composer-row"><button class="primary" id="composer-send">Draft it</button><div id="composer-examples"></div></div>
    </form>
    <div id="desk-draft" aria-live="polite"></div>
  </section>
  <div id="desk-report"></div>
  <div id="desk-ledger"></div>
</div>`);

/* ---------------------------------------------------------------- requests */

async function deskCall(path, body) {
  const response = await fetch("/api" + path, body === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => null);
  if (!response.ok) throw new Error(apiErrorMessage(data, "That did not work. Try again."));
  return data;
}
async function deskAction(button, label, work) {
  if (busy) return;
  const old = button?.innerHTML;
  setBusy(true);
  if (button) button.textContent = label;
  try {
    await work();
  } catch (error) {
    showPlayerNotice(error.message, true);
  } finally {
    setBusy(false);
    if (button?.isConnected) button.innerHTML = old;
  }
}

/* ------------------------------------------------------------------ charts */

// Lines over months, with a crosshair that reads every series at once.
function deskChart(host, { label, series, from = 0, digits = 1, zero = false, mark = null, wide = false }) {
  const W = wide ? 640 : 340, H = wide ? 210 : 150, L = 38, R = 12, T = 10, B = 22;
  const all = series.flatMap((s) => [...s.values, ...(s.low || []), ...(s.high || [])].filter((v) => v != null));
  let low = Math.min(...all, ...(zero ? [0] : [])), high = Math.max(...all, ...(zero ? [0] : []));
  const room = Math.max((high - low) * 0.12, digits ? 0.1 : 1);
  low -= room; high += room;
  const count = Math.max(...series.map((s) => s.values.length)) - 1 || 1;
  const x = (i) => L + ((W - L - R) * i) / count, y = (v) => T + ((H - T - B) * (high - v)) / (high - low);
  const steps = [0.3, 0.7].map((part) => low + (high - low) * part);
  const show = (v) => (v == null ? "–" : v.toFixed(digits));
  const path = (values) => values.map((v, i) => (v == null ? "" : `${i && values[i - 1] != null ? "L" : "M"}${x(i).toFixed(1)} ${y(v).toFixed(1)}`)).join("");
  const band = ({ low: a, high: b }) => {
    const known = a.map((v, i) => i).filter((i) => a[i] != null);
    return known.map((i, n) => `${n ? "L" : "M"}${x(i).toFixed(1)} ${y(b[i]).toFixed(1)}`).join("") + known.reverse().map((i) => `L${x(i).toFixed(1)} ${y(a[i]).toFixed(1)}`).join("") + "Z";
  };
  host.innerHTML = `<svg viewBox="0 0 ${W} ${H}" tabindex="0" role="img" aria-label="${esc(label)}">
    ${steps.map((v) => `<line x1="${L}" x2="${W - R}" y1="${y(v)}" y2="${y(v)}" class="grid"/><text x="${L - 6}" y="${y(v) + 3.5}" text-anchor="end">${show(v)}</text>`).join("")}
    ${zero ? `<line x1="${L}" x2="${W - R}" y1="${y(0)}" y2="${y(0)}" class="zero"/><text x="${L - 6}" y="${y(0) + 3.5}" text-anchor="end">0</text>` : ""}
    ${mark != null && mark >= 0 && mark <= count ? `<line x1="${x(mark)}" x2="${x(mark)}" y1="${T}" y2="${H - B}" class="mark"/>` : ""}
    <text x="${L}" y="${H - 6}">month ${from}</text><text x="${W - R}" y="${H - 6}" text-anchor="end">month ${from + count}</text>
    ${series.filter((s) => s.low).map((s) => `<path class="band" style="fill:${s.color}" d="${band(s)}"/>`).join("")}
    ${series.map((s) => `<path d="${path(s.values)}" stroke="${s.color}" ${s.low ? 'class="middle"' : ""}/>`).join("")}
    ${series.map((s) => { const i = s.values.findLastIndex((v) => v != null); return i < 0 || s.low ? "" : `<circle cx="${x(i)}" cy="${y(s.values[i])}" r="4" fill="${s.color}"/>`; }).join("")}
    <line class="cross" y1="${T}" y2="${H - B}" visibility="hidden"/></svg><div class="tip" hidden></div>`;
  const svg = host.firstElementChild, tip = host.lastElementChild, cross = svg.querySelector(".cross");
  if (zero) for (const text of svg.querySelectorAll("text[text-anchor=end]")) {
    if (text.textContent !== "0" && Math.abs(text.getAttribute("y") - y(0) - 3.5) < 12 && text.getAttribute("x") < L) text.remove();
  }
  let at = count;
  const read = (i) => {
    at = Math.max(0, Math.min(count, i));
    cross.setAttribute("x1", x(at)); cross.setAttribute("x2", x(at)); cross.setAttribute("visibility", "visible");
    tip.replaceChildren(Object.assign(document.createElement("small"), { textContent: "Month " + (from + at) }),
      ...series.map((s) => {
        const row = document.createElement("div"), key = document.createElement("i"), value = document.createElement("b");
        key.style.background = s.color; value.textContent = s.low?.[at] != null ? `${show(s.low[at])} to ${show(s.high[at])}` : show(s.values[at]);
        row.append(key, value, " " + s.name);
        return row;
      }));
    tip.hidden = false;
    tip.style.left = (x(at) / W) * 100 + "%";
    tip.classList.toggle("left", at > count / 2);
  };
  const hide = () => { tip.hidden = true; cross.setAttribute("visibility", "hidden"); };
  svg.onpointermove = (e) => { const box = svg.getBoundingClientRect(); read(Math.round((((e.clientX - box.left) / box.width) * W - L) / ((W - L - R) / count))); };
  svg.onpointerleave = svg.onblur = hide;
  svg.onfocus = () => read(at);
  svg.onkeydown = (e) => { const move = { ArrowLeft: -1, ArrowRight: 1 }[e.key]; if (move) { e.preventDefault(); read(at + move); } };
}
const signed = (v, digits = 1) => (Math.abs(v) < 0.5 * 10 ** -digits ? "0" : (v > 0 ? "+" : "−") + Math.abs(v).toFixed(digits));
const range = (low, high, digits = 1) => (signed(low, digits) === signed(high, digits) ? signed(low, digits) : `${signed(low, digits)} to ${signed(high, digits)}`);
const bandKey = (name, color) => `<span><i class="wash" style="background:${color}"></i>${esc(name)}</span>`;
// Words for a chance. Below 70% nobody should claim to know the direction.
function odds(up) {
  const sure = Math.max(up, 1 - up), way = up >= 0.5 ? "higher" : "lower";
  return sure < 0.7 ? "Could go either way" : `${sure >= 0.95 ? "Almost certainly" : "Probably"} ${way}`;
}
const oddsClass = (up, good) => (Math.max(up, 1 - up) < 0.7 ? "" : verdictClass(up - 0.5, good));
const inTen = (chance) => (chance >= 0.97 ? "Safe today" : chance <= 0.03 ? "Lost today" : `About ${Math.min(9, Math.max(1, Math.round(chance * 10)))} in 10 to pass`);
const verdictClass = (value, good) => (value * good > 0 ? "pos" : "neg");
const euros = (v) => (v ? (v > 0 ? "+" : "−") + (FRENCH ? Math.abs(v).toLocaleString("fr-FR") + " €" : "€" + Math.abs(v).toLocaleString("en-GB")) : FRENCH ? "0 €" : "€0");

/* --------------------------------------------------------- looking ahead */

function visionHtml(forecast, scenes) {
  const kinds = latestPayload.desk.metrics;
  const rows = Object.entries(forecast.metrics).filter(([key, m]) => m.notable && key !== "output")
    .sort((a, b) => peak(b) - peak(a)).slice(0, 4);
  function peak([key, m]) { return Math.max(...m.diff.map(Math.abs)) / kinds[key].notice; }
  const end = forecast.months, widest = Math.max(20, ...forecast.people.flatMap((p) => [Math.abs(p.end_low), Math.abs(p.end_high)]));
  const months = [0, 6, 12, 18, 24].filter((n) => n <= end);
  return `<div class="vision"><h3>What the ministry expects, two years on</h3>
    <p class="muted">Nobody knows how well a measure will work until it is tried. Each range covers about four outcomes in five, so one in five surprises you. It assumes the measure survives Congress and the courts, and it leaves out side effects nobody has thought of.</p>
    ${rows.length ? `<div class="series-key">${bandKey("Likely range with this decision", BLUE)}<span><i style="background:${GRAY}"></i>Without it</span></div>` : '<p class="empty-state">No figure moves enough to notice. This would be felt more in politics than in the economy.</p>'}
    <div class="vision-charts">${rows.map(([key, m]) => `<figure><figcaption>${esc(m.label)}<b class="${oddsClass(m.chance_up, m.good)}">${odds(m.chance_up)}</b></figcaption>
      <div class="plot" data-chart="${key}"></div><p>${range(m.diff_low[end], m.diff_high[end], m.digits)} ${m.unit === "%" || m.unit === "% of GDP" ? "points " : ""}against not doing it.</p></figure>`).join("")}</div>
    <h4>What it means for people</h4><p class="muted">Likely change in monthly buying power after two years, on average for people in their position.</p>
    <div class="people-bars">${forecast.people.map((p) => `<div><span><b>${esc(p.name)}</b><small>${esc(p.who)}</small></span>
      <span class="bar">${span(p.end_low, p.end_high, widest)}</span><strong>${p.end_low === p.end_high ? euros(p.end) : `${euros(p.end_low)} to ${euros(p.end_high)}`}</strong></div>`).join("")}</div>
    <div class="scenes">${scenes.map(sceneHtml).join("")}</div>
    <details class="figures"><summary>See the figures as a table</summary><table><thead><tr><th>With the decision, against without</th>${months.map((n) => `<th>Month ${n}</th>`).join("")}</tr></thead>
      <tbody>${Object.values(forecast.metrics).map((m) => `<tr><td>${esc(m.label)}</td>${months.map((n) => `<td>${range(m.diff_low[n], m.diff_high[n], m.digits)}</td>`).join("")}</tr>`).join("")}</tbody></table></details></div>`;
}
// A bar from the low end to the high end, split at zero.
function span(low, high, widest) {
  const part = (kind, size, from) => (size > 0 ? `<i class="${kind}" style="width:${Math.max(1, (50 * size) / widest)}%;margin-${kind === "plus" ? "left" : "right"}:${(50 * from) / widest}%"></i>` : "");
  return part("minus", Math.max(0, -low) - Math.max(0, -high), Math.max(0, -high)) + part("plus", Math.max(0, high) - Math.max(0, low), Math.max(0, low));
}
const sceneHtml = (s) => `<article><small>${esc(s.title)}</small><p>${esc(s.text)}</p></article>`;
function drawVision(host, forecast) {
  for (const plot of host.querySelectorAll("[data-chart]")) {
    const m = forecast.metrics[plot.dataset.chart];
    deskChart(plot, { label: `${m.label}, with and without the decision`, digits: Math.max(1, m.digits), from: forecast.from_month, mark: forecast.delay || null,
      series: [{ name: "without it", color: GRAY, values: m.without }, { name: "likely with it", color: BLUE, values: m.with, low: m.low, high: m.high }] });
  }
}

/* ------------------------------------------------------------------- draft */

const person = (id) => latestPayload.politics.stakeholders[id];
const voiceHtml = (v) => { const who = person(v.stakeholder_id); return who ? `<blockquote class="${v.supports == null ? "" : v.supports ? "for" : "against"}">${portrait(who)}<div><p>“${esc(v.quote)}”</p><cite>${esc(who.name)} · ${esc(who.role)}</cite></div></blockquote>` : ""; };

function renderDraft() {
  const host = el("desk-draft"), d = desk.draft;
  if (!d) return host.replaceChildren();
  const cost = d.yearly_cost_bn;
  const list = (items) => items.map((t) => `<li>${esc(t)}</li>`).join("");
  host.innerHTML = `<div class="draft">
    ${d.usable ? `<div class="eyebrow">${d.reader === "model" ? "Drafted by your AI model" : "Drafted by the office"}</div><h3>${esc(d.title)}</h3>
      ${d.reader === "model" || d.symbolic ? `<p>${esc(d.summary)}</p>` : ""}
      <ul class="measures">${d.changes.map((c) => `<li><b>${esc(c.text)}</b>${c.note ? `<small>${esc(c.note)}</small>` : ""}</li>`).join("")}</ul>` : ""}
    ${d.outside_power.map((t) => `<p class="notice">${icon("scale")}${esc(t)}</p>`).join("")}
    ${d.not_understood.length ? `<div class="notice">${icon("circle-help")}<div>The office could not turn this into a measure:<ul>${list(d.not_understood)}</ul></div></div>` : ""}
    ${!d.usable && d.summary ? `<p>${esc(d.summary)}</p>` : ""}
    ${d.suggestions.length ? `<div class="chips">${d.suggestions.map((t) => `<button type="button" data-say="${esc(t)}">${esc(t)}</button>`).join("")}</div>` : ""}
    ${d.usable ? `<div class="draft-facts"><span>${Math.abs(cost) < 0.05 ? "No direct cost" : `${cost > 0 ? "Costs" : "Brings in"} about €${Math.abs(cost).toFixed(1)}bn a year`}</span>${d.risks.map((t) => `<span class="risk">${esc(t)}</span>`).join("")}</div>
      <div class="voices">${d.voices.map(voiceHtml).join("")}</div>
      ${d.changes.length ? `<div id="vision-slot">${desk.vision ? "" : `<button type="button" id="look-ahead">${icon("trending-up")}Ask for a forecast</button>`}</div>` : ""}
      <h4>How do you want to do it?</h4><div class="routes" role="radiogroup" aria-label="How to decide">${d.routes.map(routeHtml).join("")}</div>
      <div class="composer-row"><button class="primary" type="button" id="decide">Decide</button><button type="button" id="drop">Put it aside</button></div>` : ""}</div>`;
  host.querySelectorAll("[data-say]").forEach((b) => (b.onclick = () => say(b.dataset.say)));
  if (!d.usable) return;
  if (!d.routes.some((r) => r.id === desk.route && r.available)) desk.route = ["executive", "bill", "budget", "statement", "decree"].find((id) => d.routes.some((r) => r.id === id && r.available)) || "";
  host.querySelectorAll("[name=route]").forEach((input) => {
    input.checked = input.value === desk.route;
    input.onchange = () => { desk.route = input.value; if (desk.vision) lookAhead(null); };
  });
  el("decide").disabled = !desk.route;
  el("decide").onclick = () => decideDraft(el("decide"));
  el("drop").onclick = () => { clearDraft(); renderDraft(); };
  if (el("look-ahead")) el("look-ahead").onclick = () => lookAhead(el("look-ahead"));
  if (desk.vision) showVision();
}
function routeHtml(r) {
  const vote = r.vote && `<em class="${r.vote.chance >= 0.7 ? "pos" : r.vote.chance <= 0.3 ? "neg" : ""}">${inTen(r.vote.chance)}</em><em>${r.vote.ayes_low === r.vote.ayes_high ? r.vote.ayes_low : `${r.vote.ayes_low}–${r.vote.ayes_high}`} yes votes</em>`;
  return `<label class="${r.available ? "" : "closed"}"><input type="radio" name="route" value="${r.id}" ${r.available ? "" : "disabled"}><span><b>${esc(r.label)}</b><small>${esc(r.when)}</small>
    <span>${esc(r.available ? r.note : r.reason)}</span>${r.available && r.censure ? `<span class="${r.censure.chance > 0.1 ? "neg" : ""}">${censureText(r.censure)}</span>` : ""}${r.available && r.referendum ? `<span>Le oui aurait entre ${r.referendum.low} et ${r.referendum.high} %. <b class="${r.referendum.chance >= 0.7 ? "pos" : r.referendum.chance <= 0.3 ? "neg" : ""}">${inTen(r.referendum.chance)}</b></span>` : ""}${r.available ? `<span class="route-cost">${vote || ""}<em>${Math.round(r.cost)} capital</em>${r.legitimacy ? `<em>${r.legitimacy} legitimacy</em>` : ""}</span>` : ""}</span></label>`;
}
function clearDraft() {
  Object.assign(desk, { draft: null, draftId: "", route: "", vision: null });
}
function say(text) {
  el("composer-text").value = text;
  el("composer").requestSubmit();
}
el("composer").onsubmit = (event) => {
  event.preventDefault();
  const text = el("composer-text").value.trim();
  if (!text) return el("composer-text").focus();
  deskAction(el("composer-send"), "Drafting…", async () => {
    const data = await deskCall("/desk/draft", { text });
    clearDraft();
    Object.assign(desk, { draft: data.draft, draftId: data.draft_id });
    setAi(data.ai);
    renderDraft();
  });
};
el("composer-text").onkeydown = (e) => { if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) el("composer").requestSubmit(); };
function lookAhead(button) {
  deskAction(button, "The ministry is working on it…", async () => {
    const draft = desk.draftId;
    desk.vision = await deskCall("/desk/envision", { draft_id: draft, route: desk.route });
    renderDraft();
  });
}
function showVision() {
  const slot = el("vision-slot"), { forecast, scenes, live } = desk.vision;
  slot.innerHTML = visionHtml(forecast, scenes);
  drawVision(slot, forecast);
  if (desk.ai?.mode === "live" && !live) {
    const ask = Object.assign(document.createElement("button"), { type: "button", textContent: "Let your AI model picture it" });
    slot.querySelector(".scenes").after(ask);
    ask.onclick = () => deskAction(ask, "Writing…", async () => {
      const written = await deskCall("/desk/imagine", { draft_id: desk.draftId, route: desk.route });
      Object.assign(desk.vision, written);
      showVision();
    });
  }
}
function decideDraft(button) {
  deskAction(button, "Signing…", async () => {
    const data = await deskCall("/desk/decide", { draft_id: desk.draftId, route: desk.route, answers_dilemma: desk.answering });
    const { decision } = data;
    clearDraft();
    desk.answering = false;
    el("composer-text").value = "";
    renderDraft();
    renderDashboard(data.state);
    showPlayerNotice(decision.status === "IN_PARLIAMENT" ? `Sent to Congress. The vote is in month ${decision.vote_month}.` : decision.status === "REFERENDUM" ? `Referendum called for month ${decision.vote_month}.` : decision.status === "IN_BUDGET" ? "Added to the budget draft. Congress votes in December." : `Decided: ${decision.title}.`);
  });
}

/* ------------------------------------------------------------------ crisis */

function renderCrisis(d) {
  const host = el("desk-crisis"), c = d.dilemma;
  if (!c) return host.replaceChildren();
  host.innerHTML = `<section class="exec-card crisis"><div class="eyebrow">On your desk this month</div><h2>${esc(c.title)}</h2><p class="lede">${esc(c.body)}</p>
    <div class="voices">${c.speakers.map((s) => voiceHtml({ ...s, quote: s.line, supports: null })).join("")}</div>
    <div class="options">${c.options.map((o) => `<article><h3>${esc(o.label)}</h3><p>${esc(o.detail)}</p>
      ${o.changes.length ? `<ul class="measures">${o.changes.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
      <div class="option-actions"><button class="primary" data-choose="${o.index}" ${o.problem ? "disabled" : ""}>Choose</button>${o.can_envision ? `<button data-ahead="${o.index}">Forecast</button>` : ""}<small>${esc(o.problem || (o.cost ? o.cost + " capital" : "No capital"))}</small></div></article>`).join("")}</div>
    <button class="own-way" type="button">${icon("messages-square")}None of these. I have my own answer.</button><small class="muted">If you advance the month without deciding, that is a decision too.</small></section>`;
  host.querySelectorAll("[data-choose]").forEach((b) => (b.onclick = () => deskAction(b, "Deciding…", async () => {
    const data = await deskCall("/desk/dilemma", { key: c.key, option: Number(b.dataset.choose) });
    desk.answering = false;
    renderDashboard(data.state);
    dialog(c.title, `<p class="lede">${esc(data.outcome)}</p><button class="primary" onclick="modal.close()">Continue</button>`);
  })));
  host.querySelectorAll("[data-ahead]").forEach((b) => (b.onclick = () => deskAction(b, "Looking…", async () => {
    const data = await deskCall("/desk/dilemma/envision", { key: c.key, option: Number(b.dataset.ahead) });
    dialog(c.options[b.dataset.ahead].label, visionHtml(data.forecast, data.scenes));
    drawVision(el("modal-content"), data.forecast);
  })));
  host.querySelector(".own-way").onclick = () => { desk.answering = true; hint(d); el("composer-text").focus(); };
}
function hint(d) {
  if (!d.dilemma) desk.answering = false;
  el("composer-hint").innerHTML = desk.answering ? `Your answer to “${esc(d.dilemma.title)}”. <button type="button" class="link">Write about something else</button>` : "English or Spanish. The office turns your words into measures and tells you what it could not do.";
  const link = el("composer-hint").querySelector("button");
  if (link) link.onclick = () => { desk.answering = false; hint(d); };
}

/* ------------------------------------------------------------- présidence */

// Only a French campaign has a President, so these texts are written in French.
function renderPresidency(data) {
  const host = el("desk-presidency"), p = data.desk.presidency;
  if (!p || data.politics.campaign_status !== "ACTIVE") return host.replaceChildren();
  const pm = p.prime_minister && person(p.prime_minister), vote = p.assembly_election_month, out = p.dissolution.outlook;
  const effects = (c) => [...c.parties.map((x) => [x.name, x.points]), ["Cohésion", c.cohesion]]
    .map(([name, n]) => `<em class="${n > 0 ? "pos" : "neg"}">${esc(name)} ${n > 0 ? "+" : "−"}${Math.abs(n)}</em>`).join("");
  const state = vote != null ? `Assemblée dissoute. Les électeurs votent au mois ${vote}.`
    : !pm ? "Matignon est vide. Sans gouvernement, vous ne pouvez rien décider."
    : p.cohabitation ? "Cohabitation : ce gouvernement a son propre programme. Vous ne ferez passer que ce que la gauche accepte."
    : `En fonction depuis le mois ${p.since}.`;
  host.innerHTML = `<section class="exec-card presidency"><div class="eyebrow">Élysée</div>
    <div class="premier">${pm ? portrait(pm) : ""}<div><h2>${pm ? esc(pm.name) : "Qui nommez-vous à Matignon ?"}</h2>${pm ? `<b>${esc(pm.role)}</b>` : ""}<p>${state}</p></div></div>
    <details ${pm || vote != null ? "" : "open"}><summary>${pm ? "Changer de Premier ministre" : "Les candidats"} · ${p.cost ? `${p.cost} capital` : "sans coût"}</summary>
      <div class="options">${p.candidates.map((c) => `<article><h3>${esc(c.name)}</h3><small>${esc(c.title)}</small><p>${esc(c.detail)}</p><div class="route-cost">${effects(c)}</div>
        <div class="option-actions"><button type="button" class="primary" data-appoint="${c.id}" ${c.problem ? "disabled" : ""}>Nommer</button><small>${esc(c.problem)}</small></div></article>`).join("")}</div>
      <p class="muted">Les points sont le soutien que chaque parti gagne ou perd tant que cette personne gouverne.</p></details>
    <details><summary>Dissoudre l’Assemblée · ${p.dissolution.cost} capital</summary>
      <p>${out ? `Si l’on votait aujourd’hui, votre parti aurait entre ${out.low} et ${out.high} sièges. Il en a ${out.now}. ${out.cohabitation < 0.03 ? "Une victoire de la gauche est très improbable." : `Risque de cohabitation : environ ${Math.round(100 * out.cohabitation)} %.`}` : esc(p.dissolution.problem)}</p>
      <button type="button" id="dissolve" ${p.dissolution.problem ? "disabled" : ""}>Dissoudre</button></details></section>`;
  const act = (button, label, path, body, done) => deskAction(button, label, async () => { renderDashboard(await deskCall(path, body)); showPlayerNotice(done); });
  host.querySelectorAll("[data-appoint]").forEach((b) => (b.onclick = () => act(b, "Nomination…", "/politics/prime-minister", { person: b.dataset.appoint }, `Vous avez nommé ${person(b.dataset.appoint).name}.`)));
  el("dissolve").onclick = () => {
    dialog("Dissoudre l’Assemblée ?", `<p>Les électeurs votent le mois prochain. C’est irréversible, et impossible à refaire pendant un an.</p>${out ? `<p>${out.low} à ${out.high} sièges pour votre parti, contre ${out.now} aujourd’hui. Si la gauche l’emporte, elle gouvernera.</p>` : ""}<button class="primary" id="dissolve-yes">Dissoudre l’Assemblée</button>`);
    el("dissolve-yes").onclick = () => { modal.close(); act(el("dissolve"), "Dissolution…", "/politics/dissolve", {}, "L’Assemblée est dissoute."); };
  };
}

/* --------------------------------------------------------------- programme */

function renderProgramme(d) {
  const host = el("desk-programme");
  if (d.can_pledge) {
    host.innerHTML = `<form class="exec-card pledges"><div class="eyebrow">Before you start</div><h2>What did you promise?</h2><p>Choose three. Voters will check them before the election in month ${d.election_month}.</p>
      <div class="pledge-grid">${d.pledges.map((p) => `<label><input type="checkbox" name="pledge" value="${p.key}"><span><b>${esc(p.label)}</b><small>${esc(p.detail)}</small></span></label>`).join("")}</div><button class="primary" disabled>Choose three</button></form>`;
    const form = host.firstElementChild, button = form.querySelector("button");
    form.onchange = () => {
      const n = form.querySelectorAll(":checked").length;
      form.querySelectorAll("input:not(:checked)").forEach((i) => (i.disabled = n >= 3));
      button.disabled = n !== 3;
      button.textContent = n === 3 ? "These are my promises" : `Choose ${3 - n} more`;
    };
    form.onsubmit = (e) => { e.preventDefault(); const pledges = [...new FormData(form).getAll("pledge")]; deskAction(button, "Saving…", async () => renderDashboard(await deskCall("/desk/programme", { pledges }))); };
  } else if (d.programme.length) {
    host.innerHTML = `<div class="promises"><small>Your promises</small>${d.programme.map((p) => `<span class="${p.broken ? "broken" : p.on_track ? "kept" : ""}"><b>${esc(p.label)}</b>${esc(p.progress)}</span>`).join("")}</div>`;
  } else host.replaceChildren();
}

/* ------------------------------------------------------------------ report */

// What just happened comes first on the page, before the next problem.
function renderNews(d) {
  const host = el("desk-news"), r = d.report, n = d.narration;
  if (!r) return host.replaceChildren();
  const moved = r.rows.filter((row) => Math.abs(row.month_change) >= d.metrics[row.key].notice);
  host.innerHTML = `<section class="exec-card news"><h2>Month ${r.month}: what happened</h2>
    ${r.events.length ? `<ul class="events">${r.events.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>` : ""}
    ${moved.length ? `<p class="moved">${moved.map((row) => `<span>${esc(row.label)} <b class="${verdictClass(row.month_change, row.good)}">${signed(row.month_change, row.digits)}</b></span>`).join("")}</p>` : r.events.length ? "" : '<p class="muted">A quiet month.</p>'}
    ${n ? `<div class="press">${n.press.map((p) => `<article><small>${esc(p.outlet)}</small><h3>${esc(p.headline)}</h3><p>${esc(p.body)}</p></article>`).join("")}</div>
      <div class="narration">${voiceHtml({ stakeholder_id: "chief_staff", supports: null, quote: n.chief_of_staff })}<article class="letter"><small>A letter from ${esc(n.letter.sender)}</small><p>${esc(n.letter.text)}</p></article></div>` : '<div id="narration-slot"></div>'}</section>`;
}

function renderReport(d) {
  const host = el("desk-report"), r = d.report;
  renderNews(d);
  if (!r) return host.replaceChildren();
  host.innerHTML = `<section class="exec-card report"><h2>What is yours and what is not</h2><p class="muted">The change since you took office. “Your decisions” is measured against copies of the country in which each decision was never taken. How people take your handling of a crisis moves voter mood, and counts under “Everything else”.</p>
    <div class="table-scroll"><table class="causes"><thead><tr><th></th><th>Now</th><th>This month</th><th>Since the start</th><th>Your decisions</th><th>Everything else</th><th>Biggest part</th></tr></thead><tbody>${r.rows.map((row) => `<tr>
      <th>${esc(row.label)}</th><td><b>${row.now.toFixed(row.digits)}</b> <small>${row.unit === "index" ? "" : esc(row.unit)}</small></td><td>${signed(row.month_change, row.digits)}</td><td>${signed(row.since_start, row.digits)}</td>
      <td class="${Math.abs(row.yours) < 0.05 ? "" : verdictClass(row.yours, row.good)}">${signed(row.yours, row.digits)}</td><td>${signed(row.world, row.digits)}</td>
      <td>${row.decisions[0] ? `<button class="link" data-open="${row.decisions[0].decision_id}">${esc(row.decisions[0].title)}</button> ${signed(row.decisions[0].effect, row.digits)}` : '<span class="muted">No measure of yours</span>'}</td></tr>`).join("")}</tbody></table></div></section>`;
  host.querySelectorAll("[data-open]").forEach((b) => (b.onclick = () => { desk.open = b.dataset.open; renderLedger(latestPayload.desk); document.getElementById("d-" + desk.open)?.scrollIntoView({ block: "center" }); }));
}

/* ------------------------------------------------------------------ ledger */

const STATUS = { IN_FORCE: "In force", IN_PARLIAMENT: "Waiting for a vote", REFERENDUM: "Voters decide", IN_BUDGET: "In the budget draft", REJECTED: "Rejected by Congress", ANNULLED: "Struck down by the court", DONE: "Done" };
function renderLedger(d) {
  const host = el("desk-ledger");
  if (!d.decisions.length) return host.replaceChildren();
  host.innerHTML = `<section class="exec-card ledger"><div class="row-title"><h2>What you have decided</h2><span class="muted">${record(d.decisions)}</span></div>${d.decisions.map((r) => `
    <details id="d-${r.decision_id}" ${desk.open === r.decision_id ? "open" : ""}><summary><span><b>${esc(r.title)}</b><small>Month ${r.month} · ${esc(r.route)}</small></span>
      <span class="status ${r.status.toLowerCase()}">${STATUS[r.status]}${r.vote_month ? ", month " + r.vote_month : ""}</span><span class="verdict">${esc(sentence(r.verdict) || (r.months.length ? "No clear effect so far." : ""))}</span></summary><div class="ledger-body"></div></details>`).join("")}</section>`;
  host.querySelectorAll("details").forEach((node, i) => {
    const fill = () => { if (node.open) { desk.open = d.decisions[i].decision_id; ledgerBody(node.lastElementChild, d.decisions[i], d); } };
    node.ontoggle = fill;
    fill();
  });
}
function record(decisions) {
  const judged = decisions.filter((r) => r.held), held = judged.filter((r) => r.held.side === "inside").length;
  return judged.length ? `The ministry’s range has held for ${held} of ${judged.length}` : "";
}
const surprise = (h) => (h.side === "inside" ? `${h.label}: inside the range you were given.` : `${h.label}: ${h.side} the range you were given.`);
const sentence = (text) => text && text[0].toUpperCase() + text.slice(1) + " than without it.";
function ledgerBody(host, r, d) {
  const keys = Object.keys(d.metrics).filter((k) => k !== "output" && r.impact[k])
    .sort((a, b) => size(b) - size(a)).slice(0, 5);
  function size(k) { return Math.max(...r.impact[k].map(Math.abs), ...(r.forecast?.diff[k] || [0]).map(Math.abs)) / d.metrics[k].notice; }
  const key = keys.includes(desk.metric[r.decision_id]) ? desk.metric[r.decision_id] : keys[0];
  host.innerHTML = `<ul class="measures">${r.changes.map((t) => `<li>${esc(t)}</li>`).join("")}</ul>
    ${r.revealed.map((x) => `<p class="notice">${icon("flag")}<span><b>Month ${x.month}. Nobody warned you:</b> ${esc(x.text)}</span></p>`).join("")}
    ${key ? `<div class="chips">${keys.map((k) => `<button type="button" data-metric="${k}" aria-pressed="${k === key}">${esc(d.metrics[k].label)}</button>`).join("")}</div>
      <p class="muted">Difference this decision made to ${esc(d.metrics[key].label.toLowerCase())}. Zero is the country without it.</p>${r.held ? `<p><b>${esc(surprise(r.held))}</b></p>` : ""}<div class="series-key"><span><i style="background:${RUST}"></i>Measured</span>${r.forecast ? bandKey("The range you were given", BLUE) : ""}</div><div class="plot wide"></div>
      ${r.frozen ? '<p class="muted">Measuring has stopped. After this long, too much else has changed.</p>' : ""}
      <h4>People, right now</h4><div class="people-now">${d.people.map((p) => { const s = r.impact["person:" + p.key]; const v = Math.round(s.at(-1)); return `<span><b>${euros(v)}</b><small>${esc(p.name)}</small></span>`; }).join("")}</div>`
      : `<p class="muted">${r.status === "DONE" ? "This was a public act. It changed minds, not figures." : r.status === "IN_FORCE" ? "It starts now. Come back next month." : "It has not taken effect."}</p>`}`;
  host.querySelectorAll("[data-metric]").forEach((b) => (b.onclick = () => { desk.metric[r.decision_id] = b.dataset.metric; ledgerBody(host, r, d); }));
  if (!key) return;
  const from = r.forecast?.from_month ?? r.months[0], length = Math.max(r.months.at(-1) - from + 1, Math.min(25, r.forecast?.diff[key].length || 0));
  const measured = Array(length).fill(null);
  measured[Math.max(0, r.effective_month - 1 - from)] = 0;
  r.months.forEach((m, i) => (measured[m - from] = r.impact[key][i]));
  const told = (part) => Array.from({ length }, (_, i) => r.forecast[part][key][i] ?? null);
  const series = [{ name: "measured", color: RUST, values: measured }];
  if (r.forecast) series.unshift({ name: "expected", color: BLUE, values: told("diff"), low: told("diff_low"), high: told("diff_high") });
  deskChart(host.querySelector(".plot"), { label: "Measured and expected effect", from, digits: d.metrics[key].digits ? 2 : 0, zero: true, wide: host.clientWidth > 520, series });
}

/* ---------------------------------------------------------------------- AI */

function setAi(status) {
  desk.ai = status;
  const label = status.mode === "live" ? `Live AI · ${status.model}` : status.mode === "error" ? "AI connection problem" : "Connect an AI model";
  el("ai-pill").className = "ai-pill " + status.mode;
  el("ai-pill").textContent = label;
  el("ai-pill").title = status.last_error || (status.mode === "live" ? "Your model reads your decisions, plays the cast and writes the press." : "The game works without one, with simpler reading and writing.");
}
el("ai-pill").onclick = async () => {
  let data;
  try { data = await deskCall("/ai"); } catch (error) { return showPlayerNotice(error.message, true); }
  const s = data.status;
  dialog("AI model", `<form id="ai-form" class="ai-form"><p>A connected model reads what you write with judgement, plays the people you talk to, and writes the press each month. The economy never depends on it.</p>
    ${s.last_error ? `<p class="notice">${esc(s.last_error)}</p>` : ""}
    <label>Provider<select name="provider"><option value="off">None, use the built-in writers</option>${data.providers.map((p) => `<option value="${p.id}">${esc(p.label)}</option>`).join("")}</select></label>
    <div data-when="key"><label>Key<input name="api_key" type="password" autocomplete="off" spellcheck="false"></label><small data-when="get-key"><a target="_blank" rel="noopener noreferrer">Get a key</a>. It is saved only on this computer. Your provider may charge for use.</small><small data-when="own-key">Leave empty if the service needs no key. It is saved only on this computer. Your provider may charge for use.</small></div>
    <div data-when="url"><label>Address<input name="base_url" spellcheck="false"></label><small>The service’s base address. It usually ends in /v1.</small></div>
    <div data-when="on"><label>Model<input name="model" spellcheck="false"></label><small>What you write and the state of the game are sent to this model.</small></div>
    <p class="form-error" role="alert"></p><button class="primary">Test and save</button></form>`);
  const form = el("ai-form"), f = form.elements;
  const sync = (keep) => {
    const p = data.providers.find((x) => x.id === f.provider.value);
    const mine = p && p.id === s.provider;
    const compatible = p?.id === "compatible";
    form.querySelector("[data-when=key]").hidden = !p?.needs_key && !compatible;
    form.querySelector("[data-when=get-key]").hidden = compatible;
    form.querySelector("[data-when=own-key]").hidden = !compatible;
    form.querySelector("[data-when=url]").hidden = !p?.custom_url;
    form.querySelector("[data-when=on]").hidden = !p;
    if (!keep || p) f.model.value = mine ? s.model : p?.default_model || "";
    f.base_url.value = mine ? s.base_url : p?.default_base_url || "";
    f.api_key.value = "";
    f.api_key.placeholder = mine && s.has_key ? "Saved. Leave empty to keep it." : "";
    f.model.placeholder = p?.id === "local" ? "For example llama3.2" : "";
    f.base_url.placeholder = compatible ? "https://openrouter.ai/api/v1" : "";
    if (p) form.querySelector("a").href = p.key_url;
    form.querySelector(".primary").textContent = p ? "Test and save" : "Save";
  };
  f.provider.value = s.provider in Object.fromEntries(data.providers.map((p) => [p.id, 1])) ? s.provider : "off";
  f.provider.onchange = () => sync();
  sync(true);
  form.onsubmit = async (e) => {
    e.preventDefault();
    const button = form.querySelector(".primary"), error = form.querySelector(".form-error"), old = button.textContent;
    button.disabled = true; button.textContent = "Asking the model…"; error.textContent = "";
    try {
      const done = await deskCall("/ai", { provider: f.provider.value, model: f.model.value, base_url: f.base_url.value, api_key: f.api_key.value || null });
      setAi(done.status);
      modal.close();
      showPlayerNotice(done.seconds == null ? "Using the built-in writers." : `Connected. The model answered in ${done.seconds} seconds.`);
      if (desk.vision) showVision();
    } catch (problem) { error.textContent = problem.message; }
    button.disabled = false; button.textContent = old;
  };
};

async function narrateMonth() {
  if (desk.ai?.mode !== "live" || !el("narration-slot")) return;
  const month = latestPayload.politics.month_tick;
  el("narration-slot").innerHTML = '<p class="muted">Your model is reading the papers…</p>';
  try {
    const data = await deskCall("/desk/narrate", {});
    if (latestPayload.politics.month_tick !== month) return;
    if (data.narration) { latestPayload.desk.narration = data.narration; renderReport(latestPayload.desk); return; }
    setAi((await deskCall("/ai")).status);
  } catch { /* The month stands without it. */ }
  el("narration-slot")?.replaceChildren();
}

/* ------------------------------------------------------------------ render */

function renderDesk(data) {
  const d = data.desk;
  if (d.month !== desk.month || data.seed !== desk.seed) {
    if (desk.draft) showPlayerNotice("The month moved on, so the draft on your desk was put aside.");
    clearDraft();
    Object.assign(desk, { month: d.month, seed: data.seed, answering: false });
    renderDraft();
  }
  renderPresidency(data);
  renderProgramme(d);
  renderCrisis(d);
  hint(d);
  renderReport(d);
  renderLedger(d);
  document.querySelector(".composer").hidden = data.politics.campaign_status !== "ACTIVE";
}
el("composer-examples").innerHTML = `<div class="chips">${EXAMPLES.slice(0, 4).map((t) => `<button type="button" data-say="${esc(t)}">${esc(t)}</button>`).join("")}</div>`;
el("composer-examples").onclick = (e) => { if (e.target.dataset.say) { el("composer-text").value = e.target.dataset.say; el("composer-text").focus(); } };
deskCall("/ai").then((data) => setAi(data.status)).catch(() => {});
updatePage();
