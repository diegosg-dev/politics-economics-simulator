const el = (id) => document.getElementById(id);
const icon = (name) =>
  `<svg class="icon" aria-hidden="true"><use href="/static/icons.svg#${name}"/></svg>`;
const modal = el("modal");
let busy = false;
const pages = {
  briefing: [
    "Executive briefing",
    "Lead Unión Cívica’s centre-right government through a divided Congress.",
  ],
  parliament: [
    "Parliament",
    "Ordinary bills need more yes than no votes after three months. Decrees take effect immediately but risk judicial review.",
  ],
  stakeholders: [
    "People",
    "Meet privately, negotiate support and follow up on promises.",
  ],
  inbox: [
    "Inbox",
    "Reply before older requests are archived. Meetings and delegated replies cost political capital.",
  ],
  press: [
    "Press & legacy",
    "Follow the headlines and track your record in office.",
  ],
  economy: [
    "Economic indicators",
    "Inspect the monthly accounts, household income and production.",
  ],
  budget: [
    "Budget",
    "Review the October proposal ahead of the December vote. Approved spending takes effect in January.",
  ],
  controls: ["Laboratory", ""],
};

function toggleMenu(open) {
  document.body.classList.toggle("menu-open", open);
  el("menu").setAttribute("aria-expanded", open);
  if (open) document.querySelector("#rail button").focus();
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") toggleMenu(false);
});
function updatePage() {
  const key = document.body.dataset.page;
  el("page-title").textContent = pages[key][0];
  el("subtitle").textContent = pages[key][1];
  if (
    key === "briefing" &&
    latestPayload?.politics.campaign_status !== "ACTIVE"
  )
    el("subtitle").textContent =
      "Your term has ended. Review the results and your record in office.";
  document
    .querySelectorAll("[data-view]")
    .forEach((n) =>
      n.setAttribute("aria-current", n.dataset.view === key ? "page" : "false"),
    );
  document
    .querySelectorAll(".executive-tab-panel")
    .forEach((n) => (n.hidden = n.id !== "exec-panel-" + key));
  document
    .querySelectorAll(".panel-box")
    .forEach(
      (n) =>
        (n.hidden = key !== (n.id === "budget-panel" ? "budget" : "economy")),
    );
  el("lab-tools").hidden = key !== "economy";
  el("metrics").hidden = [
    "economy",
    "budget",
    "press",
    "stakeholders",
  ].includes(key);
}
function go(key) {
  toggleMenu(false);
  modal.close();
  document.body.dataset.page = key;
  if (key === "stakeholders") {
    el("exec-panel-stakeholders").classList.remove("reading");
    filterContacts();
  }
  updatePage();
  document
    .querySelector(key === "controls" ? ".sidebar" : "main")
    .focus({ preventScroll: true });
  window.scrollTo(0, 0);
}
function setBusy(value) {
  busy = value;
  el("advance").inert = value;
  el("next").disabled = value || !latestPayload;
  el("rail").inert = value;
  el("workspace-grid").inert = value;
}
const metrics = [
  ["political_capital", "Political capital", "coins", "#a57122"],
  ["government_cohesion", "Cabinet cohesion", "handshake", "#217667"],
  ["government_approval", "Public approval", "users-round", "#426eaa"],
  ["institutional_legitimacy", "Legitimacy", "scale", "#975043"],
];
function renderOffice(data) {
  const p = data.politics,
    m = p.month_tick,
    done = p.campaign_status !== "ACTIVE";
  const prev = data.political_history.at(-2);
  document.body.classList.toggle("finished", done);
  el("next").innerHTML =
    (done ? "New campaign" : "Advance month") + icon("arrow-right");
  el("next").disabled = busy;
  el("term").innerHTML =
    `<div>${icon("vote")}General election</div><progress aria-label="Term progress" max="${p.election_month}" value="${m}"></progress>${done ? "Term ended" : p.election_month - m + " months remaining"}`;
  el("metrics").innerHTML = metrics
    .map(([key, title, symbol, color]) => {
      const value = p[key],
        delta = prev ? Math.round((value - prev[key]) * 10) / 10 : 0;
      return `<article style="--ink:${color}"><div>${icon(symbol)}${title}</div><b>${Math.round(value)}${key === "political_capital" ? "<small> / 100</small>" : "%"}</b>
 ${delta ? `<span class="${delta > 0 ? "pos" : "neg"}" title="Change since last month">${delta > 0 ? "+" : ""}${delta}</span>` : ""}
 <progress max="100" value="${value}" aria-label="${title}"></progress></article>`;
    })
    .join("");
  const result = p.election?.second_round && data.country.president
    ? humanizeKey(p.election.outcome.toLowerCase()) + (p.election.second_round.government_core ? ` · ${p.election.second_round.government_core}%` : "")
    : p.election
    ? humanizeKey(p.election.outcome.toLowerCase()) +
      " · " +
      p.election.government_coalition_seats +
      " " + p.blocs.government_core.short_name + " seats"
    : "Government ousted by censure";
  el("outcome").textContent = done ? result : "";
  el("outcome").hidden = !done;
  el("record").textContent =
    p.laws_enacted +
    " enacted · " +
    p.laws_rejected +
    " rejected · " +
    p.decrees_issued +
    " decrees";
  el("chamber").innerHTML = chamber(p);
  const rows = [];
  function action(symbol, title, detail, fn) {
    rows.push({ symbol, title, detail, fn });
  }
  const open = p.correspondence.filter(isOpenCorrespondence);
  if (done) {
    action("vote", "Review your term", result, () => go("press"));
    action(
      "flag",
      "Start another campaign",
      "Choose a different starting scenario.",
      () => openDialog("restart"),
    );
  } else {
    if (p.monthly_priority === null)
      action(
        "flag",
        "Set your monthly priority",
        "Choose how to spend your political capital.",
        () => openDialog("priority"),
      );
    if (p.budget_vote)
      action(
        "scroll-text",
        "Review the draft budget",
        `If the vote were today · about ${p.budget_vote.ayes} yes, ${p.budget_vote.nays} no · ${inTen(p.budget_vote.chance).toLowerCase()}`,
        () => go("budget"),
      );
    for (const person of Object.values(p.stakeholders)) {
      const promise = person.memory.find(
        (entry) => entry.kind === "PROMISE" && !entry.resolved,
      );
      if (promise)
        action(
          "handshake",
          "Promise to " + person.name,
          "Due month " + promise.due_month + " · " + promise.text,
          () => openPerson(person.stakeholder_id, "history"),
        );
    }
    if (open.length)
      action(
        "mail",
        "Review your inbox",
        open.length + " awaiting a response · " + open.at(-1).subject,
        () => go("inbox"),
      );
    for (const bill of p.bills) {
      const vote = p.vote_previews[bill.bill_id];
      if (vote)
        action(
          "gavel",
          bill.title,
          `Vote in month ${bill.vote_month} · about ${vote.ayes} yes, ${vote.nays} no, ${vote.abstentions} abstain · ${inTen(vote.chance).toLowerCase()}`,
          () => {
            selectedBillId = bill.bill_id;
            renderParliament(p);
            showDocket();
          },
        );
    }
    if (
      !Object.keys(p.vote_previews).length &&
      m + 3 <= p.election_month &&
      data.bill_catalog.some(
        (b) =>
          !p.bills.some(
            (a) =>
              a.definition_id === b.definition_id && a.status === "ENACTED",
          ),
      )
    )
      action(
        "scroll-text",
        "Introduce legislation",
        "Review proposed bills and their political costs.",
        () => go("parliament"),
      );
    if (!p.action_log.some((t) => t.startsWith("M" + m + ": Met ") || t.startsWith("M" + m + ": Rendez-vous ")))
      action(
        "users-round",
        "Hold a private meeting",
        "Build trust and negotiate support for your agenda.",
        () => {
          openPerson(null, "meeting");
        },
      );
    if (!rows.length)
      action(
        "newspaper",
        "Read the press",
        "See how the public reacted to your decisions.",
        () => go("press"),
      );
  }
  el("pending").textContent = done
    ? "Term complete"
    : rows.length + " suggested";
  el("actions").replaceChildren(
    ...rows.map(({ symbol, title, detail, fn }) => {
      const button = document.createElement("button");
      button.innerHTML = `<i>${icon(symbol)}</i><div><strong>${escapeHtml(title)}</strong><p>${escapeHtml(detail)}</p></div>${icon("chevron-right")}`;
      button.onclick = fn;
      return button;
    }),
  );
  if (rows.length > 4) {
    const extras = Array.from(el("actions").children).slice(4);
    extras.forEach((button) => (button.hidden = true));
    const more = document.createElement("button");
    more.textContent = "Show " + extras.length + " more";
    more.onclick = () => {
      extras.forEach((button) => (button.hidden = false));
      more.remove();
    };
    el("actions").append(more);
  }
  if (p.monthly_priority)
    el("actions").insertAdjacentHTML(
      "beforeend",
      `<p class="chosen">✓ ${escapeHtml(data.priorities[p.monthly_priority][0])} · completed</p>`,
    );
  el("exec-panel-press").classList.toggle("results", done);
  renderDesk(data);
}
function chamber(p) {
  const blocs = Object.values(p.blocs);
  const counts = blocs.map((b) => p.election?.seats[b.bloc_id] ?? b.seats);
  const seats = counts.reduce(
    (total, n, i) => total + (blocs[i].government ? n : 0),
    0,
  );
  const partner = blocs.find((b) => b.confidence_partner);
  const core = blocs.find((b) => b.government).short_name;
  const parties = blocs
    .map((b, i) => ({ name: b.name, color: b.color, seats: counts[i] }))
    .sort((a, b) => b.seats - a.seats);
  const legend = [
    ...parties.slice(0, 3),
    {
      name: "Other parties",
      color: "#9b987f",
      seats: parties.slice(3).reduce((n, b) => n + b.seats, 0),
    },
  ];
  // Sort by angle so each bloc occupies one continuous wedge across all rows.
  const points = [];
  const total = counts.reduce((a, b) => a + b, 0), big = total > 400;
  (big ? seatRows(total, 12, 1.95) : [26, 29, 32, 35, 38, 42, 45, 49, 54]).forEach((count, row) => {
    for (let j = 0; j < count; j++) {
      const angle = (Math.PI * (j + 0.5)) / count,
        r = 74 + row * (big ? 7.3 : 10);
      points.push({
        angle,
        x: 160 - r * Math.cos(angle),
        y: 158 - r * Math.sin(angle),
      });
    }
  });
  points.sort((a, b) => a.angle - b.angle);
  const colors = blocs.map((b) => b.color);
  const dots = blocs
    .map((b, i) =>
      points
        .splice(0, counts[i])
        .map(
          ({ x, y }) =>
            `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${big ? 2.75 : 3.7}" fill="${colors[i]}"><title>${escapeHtml(b.name)} · ${counts[i]}</title></circle>`,
        )
        .join(""),
    )
    .join("");
  return `<svg viewBox="0 0 320 163" role="img" aria-label="${seats} ${core} seats out of ${total}">${dots}<text x="160" y="130">${seats}</text><text x="160" y="149">${core} seats</text></svg>
 <div class="party-key">${legend.map((item) => `<span><i style="background:${item.color}"></i>${escapeHtml(item.name)}<b>${item.seats}</b></span>`).join("")}</div>
 <div class="majority">${p.election ? p.election.partner_seats + " seats held by potential partners" : core + " + " + partner.short_name + " · " + (seats + partner.seats) + " seats if both vote together"}</div>`;
}
function showDocket() {
  go("parliament");
  document.querySelector(".parliament-layout").scrollIntoView();
}
function dialog(title, html) {
  el("modal-title").textContent = title;
  el("modal-content").innerHTML = html;
  modal.showModal();
}
function openDialog(kind) {
  toggleMenu(false);
  if (!latestPayload) return;
  const p = latestPayload.politics;
  if (kind === "help")
    dialog(
      "How to play",
      `<p>You lead Unión Cívica, a centre-right minority government in Spain. The people and parties are fictional. In month 48 voters elect a new Congress.</p><h3>Say what you want</h3><p>Write a decision on your desk in your own words. The office turns it into measures, tells you what it could not do, and shows who will be for and against.</p><h3>Look ahead</h3><p>Before you decide, ask the ministry for a forecast. It gives a likely range, not an answer: about one time in five, reality lands outside it. Nobody can see side effects that nobody expects, and parties and judges can surprise you too.</p><h3>Choose how</h3><p>An order is quick but limited. A decree works at once, and Congress must confirm it next month. A bill takes three months and needs more yes than no votes. From October to December you can also put money and tax rates in the budget.</p><h3>Live with it</h3><p>Every month the desk shows what changed and how much of it is yours, measured against a Spain that never took the decision. Crises will not wait: if you ignore one, that has a price too.</p><h3>Political capital</h3><p>Decisions, meetings and crises spend it. It drifts back towards what your approval and your cabinet’s unity can support.</p><h3>AI model</h3><p>Connect a model on your desk to have your words read with judgement, the cast played live and the press written each month. The game also works without one.</p>`,
    );
  if (kind === "restart") {
    dialog(
      "New campaign",
      `<form onsubmit="resetSim(event)"><p>This replaces the campaign you are playing.</p>
 <label>Country<select name="country">${Object.entries(COUNTRY_CHOICES).map(([code, c]) => `<option value="${code}" ${code === latestPayload.country.code ? "selected" : ""}>${c.option}</option>`).join("")}</select></label>
 <label>Starting scenario<select name="scenario"></select></label>
 <label>Simulation seed<input name="seed" type="number" min="0" max="4294967295" required value="${latestPayload.seed}"></label>
 <label><input name="shocks" type="checkbox" ${latestPayload.enable_stochastic_shocks ? "checked" : ""}> Random shocks</label><button class="primary">Replace campaign</button></form>`,
    );
    const form = el("modal-content").querySelector("form");
    const fill = () => {
      form.elements.scenario.innerHTML = Object.entries(COUNTRY_CHOICES[form.elements.country.value].scenarios)
        .map(([id, title]) => `<option value="${id}">${title}</option>`).join("");
    };
    form.elements.country.onchange = fill;
    fill();
  }
  if (kind === "skip") {
    const remaining = p.election_month - p.month_tick;
    dialog(
      "Fast forward",
      `<p>Votes and budgets resolve without you. Time stops when a new crisis reaches your desk.</p>` +
        [3, 6, 12, remaining]
          .filter((n) => n < remaining)
          .concat(remaining)
          .map(
            (n) =>
              `<button onclick="stepMonths(${n})">${n === remaining ? "To election" : n + " months"} · Month ${p.month_tick + n}</button>`,
          )
          .join(""),
    );
  }
  if (kind === "priority") {
    dialog(
      "Monthly priority",
      "<p>Choose once this month. Changes take effect immediately.</p>",
    );
    for (const [key, [title, effects]] of Object.entries(
      latestPayload.priorities,
    )) {
      const button = document.createElement("button");
      button.disabled = Object.entries(effects).some(([field, n]) =>
        n < 0 ? p[field] + n < 0 : p[field] >= 100,
      );
      button.innerHTML =
        escapeHtml(title) +
        "<p>" +
        Object.entries(effects)
          .map(([field, n]) => {
            const change = Math.min(100 - p[field], n);
            return (
              metrics.find((row) => row[0] === field)[1] +
              " " +
              (change > 0 ? "+" : "") +
              Number(change.toFixed(1))
            );
          })
          .join(" · ") +
        "</p>";
      button.onclick = () => {
        modal.close();
        campaignRequest(
          "/api/politics/priority",
          { priority: key, month: p.month_tick },
          title + " · priority completed.",
        );
      };
      el("modal-content").append(button);
    }
  }
}
async function stepMonths(months, ignoring = false) {
  if (busy) return;
  const before = latestPayload.politics;
  if (before.campaign_status !== "ACTIVE") return openDialog("restart");
  const crisis = latestPayload.desk.dilemma;
  if (crisis && !ignoring)
    return dialog(
      crisis.title,
      `<p>You have not answered this. If the month passes, people will take that as your answer.</p><button class="primary" onclick="go('desk')">Back to the desk</button> <button onclick="stepMonths(${months}, true)">Say nothing and go on</button>`,
    );
  modal.close();
  const data = await campaignRequest(
    "/api/step",
    { months, stop_at_term: true, stop_at_crisis: true },
    null,
  );
  if (!data) return;
  const p = data.politics;
  go(p.campaign_status === "ACTIVE" ? "desk" : "press");
  narrateMonth();
  if (months > 1) {
    const changes = p.action_log.filter(
      (t) => Number(t.match(/^M(\d+)/)?.[1]) > before.month_tick,
    );
    changes.unshift(
      metrics
        .map(
          ([field, name]) =>
            name + " " + Math.round(before[field]) + " → " + Math.round(p[field]),
        )
        .join(" · "),
    );
    dialog(
      "Month " + p.month_tick + " report",
      changes.map((t) => "<p>" + escapeHtml(t) + "</p>").join("") +
        '<button class="primary" onclick="modal.close()">Continue</button>',
    );
  }
}
// Each country is named in its own language, whatever the page is written in.
const COUNTRY_CHOICES = {
  es: {
    option: "Spain · in English",
    title: "Spain", play: "Play in English", detail: "133 of 350 seats, seventeen regions with their own parties, and expensive rent.",
    scenarios: {
      baseline_consensus: "Unión Cívica · 133 seats, 52 outside allies",
      fragmented_cortes: "Fragmented Congress · 118 UC seats",
      stagflation_energy_shock: "Energy shock · 5.8% inflation",
      sovereign_spread_crisis: "Debt crisis · frozen budget",
    },
  },
  fr: {
    option: "France · Premier ministre · en français",
    title: "France · Premier ministre", play: "Jouer en français", detail: "188 sièges sur 577, un gros déficit, la rue, et l’article 49.3.",
    scenarios: {
      baseline_consensus: "Cap Républicain · 188 sièges, 76 députés qui s’abstiennent",
      fragmented_cortes: "Assemblée éclatée · 158 sièges",
      stagflation_energy_shock: "Choc énergétique · 5,8 % d’inflation",
      sovereign_spread_crisis: "Crise de la dette · budget bloqué",
    },
  },
};
COUNTRY_CHOICES["fr-president"] = {
  ...COUNTRY_CHOICES.fr,
  option: "France · Président de la République · en français",
  title: "France · Président", detail: "Cinq ans à l’Élysée : nommer le Premier ministre, dissoudre, convoquer un référendum, et se faire réélire.",
};
function chooseCountry() {
  dialog(
    "Choose a country · Choisissez un pays",
    `<div class="countries">${Object.entries(COUNTRY_CHOICES).map(([code, c]) => `<button type="button" data-country="${code}" lang="${code.slice(0, 2) === "fr" ? "fr" : "en"}"><i class="flag ${code.slice(0, 2)}"></i><span><b>${c.title}</b><small>${c.detail}</small><em>${c.play}</em></span></button>`).join("")}</div>`,
  );
  el("modal-content").querySelectorAll("[data-country]").forEach((b) => (b.onclick = () => {
    modal.close();
    campaignRequest("/api/reset", { country: b.dataset.country, seed: Math.floor(Math.random() * 1e6) }, null);
  }));
}
async function resetSim(e) {
  e.preventDefault();
  const form = new FormData(e.target);
  modal.close();
  const data = await campaignRequest(
    "/api/reset",
    {
      country: form.get("country"),
      scenario: form.get("scenario"),
      seed: Number(form.get("seed")),
      enable_stochastic_shocks: form.has("shocks"),
    },
    "New campaign started.",
  );
  if (data) {
    resetPeople();
    desk.month = -1;
    renderDesk(data);
    go("desk");
  }
}
function showNewBill(data) {
  selectedBillId = data.politics.bills.at(-1).bill_id;
  renderParliament(data.politics);
  showDocket();
}
function reviewBill(index, route) {
  const bill = politicalViewCache.catalog[index];
  const decree = route === "decree";
  const month = latestPayload.politics.month_tick + 3;
  dialog(
    bill.title,
    `<p>${escapeHtml(bill.summary)}</p><p>${decree ? "Immediate effect. Legitimacy falls and the court may annul the decree." : month > latestPayload.politics.election_month ? "The vote would fall after the election." : "Vote in month " + month + ". You need more yes than no votes."}</p><button class="primary">${decree ? "Issue decree" : "Table bill"} · ${(bill.political_cost * (decree ? 1.15 : 1)).toFixed(1)} capital</button>`,
  );
  el("modal-content").querySelector("button").onclick = async () => {
    modal.close();
    const data = await introduceBill(index, route);
    if (data) showNewBill(data);
  };
}
function draftCustomBill() {
  go("desk");
  el("composer-text").focus();
}
setBusy(true);
fetchState()
  .then(() => latestPayload.fresh && chooseCountry())
  .catch(() =>
    showPlayerNotice("Could not load campaign. Reload to retry.", true),
  )
  .finally(() => setBusy(false));

function partyRole(party) {
  if (party.government) return "Centre-right government";
  if (party.confidence_partner) return "National right · outside support";
  return (
    party.territory ||
    (party.bloc_id === "social" ? "Centre-left opposition" : "Left opposition")
  );
}
function renderParties(p) {
  const parties = Object.values(p.blocs).map((b) => ({
    ...b,
    seats: p.election?.seats[b.bloc_id] ?? b.seats,
  }));
  document.querySelector(".caucuses summary span").textContent = p.election
    ? latestPayload.country.seats + " seats · election result"
    : latestPayload.country.seats + " seats · fictional legislature";
  const vote = p.budget_vote;
  el("budget-votes").innerHTML = vote
    ? `<b>If the vote were today · about ${vote.ayes} yes, ${vote.nays} no, ${vote.abstentions} abstain · ${inTen(vote.chance).toLowerCase()}</b><div class="vote-lines">${parties.map((b, i) => `<button onclick="openDelegation(${i})">${escapeHtml(b.short_name)} · ${vote.bloc_line[b.bloc_id]}</button>`).join("")}</div>`
    : "";
  el("party-directory").innerHTML = parties
    .map((b, index) => ({ b, index }))
    .sort((a, c) => c.b.seats - a.b.seats)
    .map(
      ({ b, index }) => `
    <button onclick="openDelegation(${index})" style="--party:${b.color}">
    <span><b>${escapeHtml(b.name)}</b><small>${escapeHtml(p.election ? b.territory || b.short_name : partyRole(b))}</small></span><strong>${b.seats}</strong></button>`,
    )
    .join("");
}
