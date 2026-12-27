// Portraits use a small set of interchangeable illustrated features.
const cast = {
  horizon_whip: [1, 2, 0, 2, "glasses"],
  catalan_whip: [0, 0, 1, 3, "beard"],
  basque_left_whip: [2, 0, 0, 5],
  galicia_whip: [3, 2, 1, 1],
  islands_whip: [1, 1, 2, 0],
  national_whip: [4, 0, 1, 5],
  south_whip: [3, 0, 2, 2, "glasses"],
  levant_whip: [0, 1, 1, 0, "beard"],
  navarre_whip: [2, 2, 0, 1],
  common_whip: [3, 2, 0, 3, "glasses"],
  neighbours_whip: [0, 0, 2, 2, "glasses"],
  chief_staff: [1, 0, 0, 0],
  president: [4, 4, 0, 4],
  economy_minister: [0, 1, 1, 1, "glasses"],
  labour_minister: [2, 2, 2, 2],
  welfare_minister: [3, 3, 1, 3],
  interior_minister: [0, 0, 2, 4, "beard"],
  technocrat_baron: [4, 4, 0, 5, "glasses"],
  oldguard_baron: [2, 1, 1, 3, "glasses"],
  regional_baron: [0, 2, 1, 0, "beard"],
  industrial_unions: [4, 0, 2, 2, "beard"],
  service_unions: [1, 0, 3, 1],
  employers: [0, 1, 2, 4],
  infra_ceo: [3, 0, 0, 2, "glasses"],
  retail_ceo: [0, 2, 0, 5],
  bank_chair: [2, 3, 1, 0, "glasses"],
  tech_ceo: [0, 0, 1, 1, "glasses"],
  brussels: [1, 3, 0, 4],
  central_banker: [4, 1, 0, 1, "glasses"],
  us_envoy: [2, 3, 0, 3],
  core_envoy: [0, 4, 0, 2],
  china_envoy: [0, 0, 1, 0],
  south_envoy: [3, 0, 3, 5],
  court_president: [3, 1, 1, 1, "glasses"],
  pensioners: [4, 1, 2, 0, "beard"],
  housing_movement: [1, 2, 1, 5],
  opposition_leader: [0, 4, 2, 3, "glasses"],
};
function portrait(person) {
  const [style, h, s, c, detail] = cast[person.stakeholder_id] || [0, 0, 1, 1];
  const hair = ["#362e32", "#c8bfb1", "#8d4932", "#c09458", "#665a54"][h];
  const skin = ["#f5c5a1", "#e9ae83", "#ce8965", "#ae6948"][s];
  const [bg, coat] = [
    ["#d1e4dc", "#215246"],
    ["#d7e4f0", "#304963"],
    ["#fae0b7", "#8d483b"],
    ["#f5d6cf", "#663e49"],
    ["#e9dfc9", "#44494e"],
    ["#dde0cc", "#5a6845"],
  ][c];
  const long = style === 1 || style === 2;
  const top = [
    "M26 44Q19 22 33 16Q40 5 66 13Q81 14 73 43L68 32L64 25Q49 34 31 30Z",
    "M27 48C12 15 45 4 57 11Q87 13 73 50L60 23Q53 36 30 36Z",
    "M25 51C9 17 42 5 54 11C79 4 90 44 71 50L62 25Q50 46 27 37Z",
    "M24 50C13 0 84 1 74 50L66 32Q52 32 44 22Q40 31 29 36Z",
    "M26 50Q17 32 31 24L30 40ZM74 50Q83 32 69 24L70 40Z",
  ][style];
  return `<svg class="portrait" viewBox="0 0 100 100" aria-hidden="true"><rect width="100" height="100" fill="${bg}"/>
 ${long ? `<path fill="${hair}" d="M22 39Q22 12 50 12T78 39L83 76Q50 88 17 76Z"/>` : ""}
 ${style === 3 ? `<circle cx="55" cy="16" r="15" fill="${hair}"/>` : ""}
 <path d="M6 105Q8 80 37 75H63Q92 80 94 105" fill="${coat}"/>
 <path d="M39 59H61V78L50 95L39 78Z" fill="${skin}"/>
 <path d="M39 61H61V70L39 77Z" fill="#783225" opacity=".23"/>
 <path d="M39 73L50 88L61 73L67 77L58 100H42L33 77Z" fill="#fff9ee"/>
 <path d="M26 43C15 37 21 59 29 56Q34 70 50 71Q66 70 71 56C79 59 85 37 74 43Q76 16 50 16T26 43Z" fill="${skin}"/>
 <path d="${top}" fill="${hair}"/>
 ${detail === "beard" ? `<path d="M27 45Q33 60 43 56Q50 53 57 56Q67 60 73 45Q71 72 50 73Q29 72 27 45" fill="${hair}"/>` : ""}
 <g fill="#382d2a"><circle cx="39" cy="44" r="2"/><circle cx="61" cy="44" r="2"/></g>
 <g fill="none" stroke-linecap="round"><path stroke="${hair}" stroke-width="2.6" d="M34 38L43 37M57 37L66 38"/>
 <path d="M50 44L47 52L51 53" stroke="#975841" stroke-width="1.5"/>
 <path d="M44 59Q50 63 56 59" stroke="${detail === "beard" ? "#ffc9a9" : "#88422e"}" stroke-width="2"/>
 ${detail === "glasses" ? '<path d="M29 41H46Q48 52 38 52Q29 52 29 41M54 41H71Q71 52 62 52Q52 52 54 41M46 43H54" stroke="#303b42" stroke-width="2"/>' : ""}</g></svg>`;
}

let personId = null,
  personTab = "meeting",
  feedback = "";
const drafts = new Map();
const pendingPromises = (a) =>
  a.memory.filter((m) => m.kind === "PROMISE" && !m.resolved);
const hasMet = (a) =>
  a.conversation.length ||
  a.memory.some((m) =>
    ["CONSULTATION", "PROMISE", "PRESSURE"].includes(m.kind),
  );
const messagesFor = (a) =>
  politicalViewCache.correspondence.filter(
    (m) => m.sender_id === a.stakeholder_id && isOpenCorrespondence(m),
  );
const fold = (value) =>
  value
    .normalize("NFD")
    .replace(/\p{Diacritic}/gu, "")
    .toLowerCase();
function resetPeople() {
  personId = null;
  personTab = "meeting";
  feedback = "";
  drafts.clear();
  clearFilters();
}
function clearFilters() {
  el("contact-search").value = "";
  el("group-filter").value = "all";
  el("contact-order").value = "default";
  filterContacts();
}
function openDelegation(index) {
  const bloc = Object.values(latestPayload.politics.blocs)[index];
  if (bloc.negotiator) return openPerson(bloc.negotiator, "meeting");
  openPerson(null, "meeting");
  el("contact-search").value = bloc.name;
  filterContacts();
}
function openSender(index) {
  openPerson(politicalViewCache.correspondence[index].sender_id, "meeting");
}
function openPerson(id, tab) {
  personId = id;
  personTab = tab;
  feedback = "";
  clearFilters();
  go("stakeholders");
  if (id) {
    selectPerson(id);
    const selected = el("contacts").querySelector("[aria-pressed=true]");
    if (selected)
      el("contacts").scrollTop +=
        selected.getBoundingClientRect().top -
        el("contacts").getBoundingClientRect().top;
  }
}
function selectPerson(id) {
  if (personId !== id) {
    personTab = "meeting";
    feedback = "";
  }
  personId = id;
  document
    .querySelectorAll(".contact")
    .forEach((button) =>
      button.setAttribute("aria-pressed", button.dataset.id === id),
    );
  el("exec-panel-stakeholders").classList.add("reading");
  renderPerson();
  el("person").focus({ preventScroll: true });
  if (matchMedia("(max-width:760px)").matches) window.scrollTo(0, 0);
}
function refreshPeople() {
  feedback = "";
  if (document.body.dataset.page === "stakeholders") filterContacts();
}
function filterContacts() {
  const query = fold(el("contact-search").value.trim());
  const filter = el("group-filter").value;
  const sort = el("contact-order").value;
  const people = politicalViewCache.stakeholders.filter((a) => {
    const bloc = latestPayload.politics.blocs[a.linked_bloc];
    const text = [
      a.name,
      a.role,
      a.faction,
      bloc?.name,
      bloc?.territory,
      bloc?.short_name,
      ...a.red_lines,
    ].join(" ");
    return (
      fold(text).includes(query) &&
      (filter === "all" ||
        (filter === "cabinet" && a.is_minister) ||
        (filter === "regions" && bloc?.territory) ||
        (filter === "parties" && bloc) ||
        (filter === "promises" && pendingPromises(a).length) ||
        (filter === "unread" && messagesFor(a).length) ||
        (filter === "recent" && hasMet(a)))
    );
  });
  if (sort === "trust") people.sort((a, b) => a.trust_score - b.trust_score);
  if (sort === "influence")
    people.sort((a, b) => b.leverage_weight - a.leverage_weight);
  if (sort === "name") people.sort((a, b) => a.name.localeCompare(b.name));
  if (!people.some((a) => a.stakeholder_id === personId)) {
    personId = people[0]?.stakeholder_id;
    personTab = "meeting";
    feedback = "";
  }
  el("match-count").textContent =
    people.length + " / " + politicalViewCache.stakeholders.length;
  const list = el("contacts");
  const y = list.scrollTop;
  list.replaceChildren(
    ...people.map((a) => {
      const button = document.createElement("button");
      button.className = "contact";
      button.dataset.id = a.stakeholder_id;
      button.setAttribute("aria-pressed", personId === a.stakeholder_id);
      button.onclick = () => selectPerson(a.stakeholder_id);
      const note = pendingPromises(a).length
        ? "Open promise"
        : messagesFor(a).length
          ? "Unread"
          : a.trust_score < 0
            ? "Low trust"
            : "";
      button.innerHTML =
        portrait(a) +
        `<span><b>${escapeHtml(a.name)}</b><small>${escapeHtml(a.role)}</small>${note ? `<em>${note}</em>` : ""}</span>${icon("chevron-right")}`;
      return button;
    }),
  );
  list.scrollTop = y;
  if (!people.length)
    list.innerHTML =
      '<p>No matching contacts.</p><button onclick="clearFilters()">Clear filters</button>';
  renderPerson();
}
function showPersonTab(tab) {
  personTab = tab;
  renderPerson();
  el("person")
    .querySelector("[aria-pressed=true]")
    ?.focus({ preventScroll: true });
}
function renderPerson() {
  const a = latestPayload.politics.stakeholders[personId];
  const profile = el("person");
  if (!a) {
    profile.innerHTML =
      "<h2>Select a contact</h2><p>Change your search or filters to see people here.</p>";
    return;
  }
  const p = latestPayload.politics,
    bloc = p.blocs[a.linked_bloc];
  const promises = pendingPromises(a);
  const mail = messagesFor(a);
  const ballots = p.bills.filter((b) => p.vote_previews[b.bill_id]);
  const active = p.campaign_status === "ACTIVE";
  const score = (label, value) =>
    `<div title="Range −100 to 100">${label} <b class="${value < 0 ? "neg" : "pos"}">${Math.round(value)}</b><progress aria-label="${label}" max="200" value="${value + 100}" style="--ink:${value < 0 ? "#ab4834" : "#277563"}"></progress></div>`;
  profile.innerHTML = `
 <button class="back-list" onclick="el('exec-panel-stakeholders').classList.remove('reading')">← All contacts</button>
 <div class="identity">${portrait(a)}<div><small>${escapeHtml(a.faction)}</small><h2>${escapeHtml(a.name)}</h2><p>${escapeHtml(a.role)}</p></div></div>
 <div class="rapport">${score("Trust", a.trust_score)}${score("Satisfaction", a.ideological_satisfaction)}</div>
 <dl><dt>Red lines</dt><dd>${escapeHtml(a.red_lines.join(" · "))}</dd>
 <dt>Affiliation</dt><dd>${bloc ? escapeHtml(bloc.name) + " · " + (p.election?.seats[bloc.bloc_id] ?? bloc.seats) + " seats · " + Math.round(bloc.support) + "/100 support" : "No parliamentary bloc"}</dd>
 <dt>Influence</dt><dd>${a.leverage_weight.toFixed(2)} · ${hasMet(a) ? "Last contact in month " + a.last_contacted_month : "No previous contact"}</dd></dl>
 ${bloc && ballots.length ? `<details class="ballots"><summary>${ballots.length} pending vote${ballots.length === 1 ? "" : "s"} · View projected support</summary>${ballots.map((b) => `<p>${escapeHtml(b.title)} · ${p.vote_previews[b.bill_id].bloc_ayes[a.linked_bloc]} of ${bloc.seats} in this bloc · ${p.vote_previews[b.bill_id].ayes} total</p>`).join("")}</details>` : ""}
 <div class="profile-tabs">${[
   ["meeting", "Meeting"],
   ["chat", "Conversation"],
   [
     "history",
     "History" + (promises.length ? " (" + promises.length + ")" : ""),
   ],
 ]
   .map(
     ([key, title]) =>
       `<button onclick="showPersonTab('${key}')" aria-pressed="${personTab === key}">${title}</button>`,
   )
   .join("")}</div>
 <div role="status" id="meeting-result" ${feedback ? "" : "hidden"}>${escapeHtml(feedback)}</div>
 <div id="person-content"></div>`;
  const content = el("person-content");
  if (personTab === "meeting") {
    content.innerHTML =
      (latestPayload.positions?.[personId]
        ? `<blockquote>“${escapeHtml(latestPayload.positions[personId])}”</blockquote>`
        : "") +
      (mail.length
        ? `<p class="letter">${escapeHtml(mail[0].subject)} <button onclick="go('inbox')">Open inbox →</button></p>`
        : "") +
      (promises.length
        ? `<button class="commitment" onclick="showPersonTab('history')">${promises.length} open · Next promise due in month ${Math.min(...promises.map((m) => m.due_month))} →</button>`
        : "");
    if (!active) {
      content.innerHTML +=
        "<p>Your term has ended. You can still review past conversations.</p>";
      return;
    }
    if (bloc?.territory && ballots.length) {
      content.innerHTML += ballots
        .map((bill, index) => {
          const vote = p.vote_previews[bill.bill_id];
          const signed = bill.territorial_pacts.includes(bloc.bloc_id);
          return `<div class="pact"><b>${escapeHtml(bill.title)}</b>
          <p>${escapeHtml(bloc.short_name)} · ${vote.bloc_line[bloc.bloc_id]} · ${bloc.seats} seats</p>
          <p>${escapeHtml(bloc.demand)}.</p>
          ${
            signed
              ? "Consultation agreed · see History"
              : `<small>+12 support on this bill · −2 ${p.blocs.national.short_name} support · follow up by month ${bill.vote_month}</small>
          <button class="primary" data-pact="${index}" ${a.trust_score < 15 || p.political_capital < 4 ? "disabled" : ""}>${a.trust_score < 15 ? "Needs 15 trust" : "Agree to consultation · 4 capital"}</button>`
          }
          <button class="sender" onclick="showDocket()">Back to Congress →</button></div>`;
        })
        .join("");
    }
    content.innerHTML += `<div class="row-title"><h3>Choose an approach</h3><span>${icon("coins")}${p.political_capital.toFixed(1)} capital</span></div>`;
    content.querySelectorAll("[data-pact]").forEach(
      (button) =>
        (button.onclick = () => {
          const bill = ballots[button.dataset.pact];
          selectedBillId = bill.bill_id;
          contactAction(
            "pact",
            { bill_id: bill.bill_id, bloc_id: bloc.bloc_id },
            "Consultation agreed",
          );
        }),
    );
    for (const [key, title, symbol, cost, description] of [
      [
        "listen",
        "Listen",
        "messages-square",
        3,
        "Build trust and satisfaction without making a promise.",
      ],
      [
        "conciliate",
        "Offer a compromise",
        "handshake",
        6,
        `Promise a consultation within six months.${bloc ? " Gain 3 points of bloc support." : ""}`,
      ],
      [
        "pressure",
        "Apply pressure",
        "gavel",
        9,
        `${bloc ? "Gain 7 points of bloc support. " : ""}Lose trust and 2 cohesion. The meeting could leak.`,
      ],
    ]) {
      const button = document.createElement("button");
      button.className = "approach";
      button.disabled = p.political_capital < cost;
      button.innerHTML =
        icon(symbol) +
        `<span><b>${title}</b><small>${description}</small></span><strong>−${cost}</strong>`;
      button.onclick = () => contactAction("meeting", { approach: key }, title);
      content.append(button);
    }
  } else if (personTab === "chat") {
    content.innerHTML = `<div id="transcript">${a.conversation.map((turn) => `<small>Month ${turn.month}${turn.leaked ? " · Leaked to the press" : ""}</small><p class="outgoing">${escapeHtml(turn.message)}</p><p>${escapeHtml(turn.reply)}</p>`).join("") || "<p>Ask what matters to them before making an offer.</p>"}</div>`;
    if (!active) return;
    content.innerHTML += `<div class="prompts"><button>What are your priorities?</button><button>Can I count on your vote?</button>${promises.length ? "<button>What have I promised?</button>" : ""}</div>
 <form id="conversation-form"><textarea aria-label="Private message" placeholder="Write a private message…" maxlength="1200" required rows="3"></textarea>
 <div class="row-title"><small>Only your first message each month can build support. Explicit offers can create promises.</small><button class="primary">Send</button></div></form>`;
    const field = content.querySelector("textarea");
    field.value = drafts.get(personId) || "";
    field.oninput = () => drafts.set(personId, field.value);
    content.querySelectorAll(".prompts button").forEach(
      (b) =>
        (b.onclick = () => {
          field.value = b.textContent;
          field.oninput();
          field.focus();
        }),
    );
    el("conversation-form").onsubmit = (e) => {
      e.preventDefault();
      if (field.value.trim())
        contactAction("chat", { message: field.value.trim() }, "Conversation");
    };
    el("transcript").scrollTop = el("transcript").scrollHeight;
  } else {
    const entries = a.memory.slice().reverse();
    content.innerHTML = promises
      .map(
        (m) =>
          `<div class="promise"><b>Due month ${m.due_month}</b><p>${escapeHtml(m.text)}</p>${m.verifiable_key ? "<small>Checked automatically against the budget after the deadline.</small>" : ""}</div>`,
      )
      .join("");
    if (active && promises.some((m) => !m.verifiable_key))
      content.innerHTML += `<button class="primary" id="keep" ${p.political_capital < 3 ? "disabled" : ""}>Honour next consultation · 3 capital</button>`;
    const history = entries
      .filter((m) => m.kind !== "PROMISE" || m.resolved)
      .map((m) => ({
        month: m.month,
        text: m.text,
        label:
          m.kind === "PROMISE"
            ? m.is_broken
              ? "Broken"
              : "Kept"
            : humanizeKey(m.kind.toLowerCase()),
      }));
    history.push(
      ...a.conversation
        .slice()
        .reverse()
        .map((t) => ({
          month: t.month,
          label: "Private conversation",
          text: t.reply,
        })),
    );
    content.innerHTML +=
      history
        .sort((a, b) => b.month - a.month)
        .map(
          (m) =>
            `<div class="note"><b>Month ${m.month} · ${escapeHtml(m.label)}</b><p>${escapeHtml(m.text)}</p></div>`,
        )
        .join("") ||
      (!promises.length ? "<p>No previous meetings or promises.</p>" : "");
    if (el("keep"))
      el("keep").onclick = () =>
        contactAction("promise", {}, "Promise honoured");
  }
}
async function contactAction(type, body, label) {
  const id = personId;
  const before = latestPayload.politics;
  const a = before.stakeholders[id];
  const endpoint =
    type === "chat" ? "/api/dmaster/meeting/chat" : "/api/politics/" + type;
  const data = await campaignRequest(endpoint, { stakeholder_id: id, ...body });
  if (!data) return;
  const after = data.politics,
    b = after.stakeholders[id];
  if (type === "chat") drafts.delete(id);
  const changes = [];
  function delta(name, old, current) {
    const diff = Math.round((current - old) * 10) / 10;
    if (diff) changes.push(name + " " + (diff > 0 ? "+" : "") + diff);
  }
  delta("Trust", a.trust_score, b.trust_score);
  delta("Satisfaction", a.ideological_satisfaction, b.ideological_satisfaction);
  if (a.linked_bloc)
    delta(
      "Bloc support",
      before.blocs[a.linked_bloc].support,
      after.blocs[a.linked_bloc].support,
    );
  if (type === "pact")
    delta(
      before.blocs.national.short_name + " support",
      before.blocs.national.support,
      after.blocs.national.support,
    );
  delta("Cohesion", before.government_cohesion, after.government_cohesion);
  delta("Approval", before.government_approval, after.government_approval);
  delta(
    "Legitimacy",
    before.institutional_legitimacy,
    after.institutional_legitimacy,
  );
  delta("Capital", before.political_capital, after.political_capital);
  for (const bill of before.bills) {
    const old = before.vote_previews[bill.bill_id],
      now = after.vote_previews[bill.bill_id];
    if (old && now && (old.ayes !== now.ayes || old.nays !== now.nays))
      changes.push(
        bill.title +
          " · " +
          old.ayes +
          "–" +
          old.nays +
          " → " +
          now.ayes +
          "–" +
          now.nays,
      );
  }
  if (pendingPromises(b).length > pendingPromises(a).length)
    changes.push(
      "New promise due in month " + pendingPromises(b).at(-1).due_month,
    );
  if (
    (type === "chat" && b.conversation.at(-1)?.leaked) ||
    (body.approach === "pressure" &&
      after.government_approval < before.government_approval)
  )
    changes.push("Leaked to the press");
  if (personId !== id) {
    personId = id;
    clearFilters();
    selectPerson(id);
    personTab = "history";
  }
  feedback = label + " · " + (changes.join(" · ") || "No change in standing");
  renderPerson();
  if (type !== "chat")
    el("meeting-result").scrollIntoView({ block: "nearest" });
  if (type === "chat") {
    const transcript = el("transcript");
    transcript.scrollTop = transcript.scrollHeight;
    if (!matchMedia("(max-width:760px)").matches)
      el("conversation-form")
        ?.querySelector("textarea")
        .focus({ preventScroll: true });
  }
}
