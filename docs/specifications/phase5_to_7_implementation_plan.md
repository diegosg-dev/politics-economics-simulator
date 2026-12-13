# Phase 5–7 Engineering & Design Plan: _The LLM-Driven Constrained Executive_

> [!IMPORTANT]
> **Core Architectural Mandate: LLM-First Generative Statecraft Anchored in Deterministic Math**
> The foundational soul of this project (from **[Brain Dump.md](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Brain%20Dump.md)**, **[Full Philosophy of the Game.md](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Full%20Philosophy%20of%20the%20Game.md)**, and **[Master Specification v3.0](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/master_architecture_systems_specification.md)**) is **not** a menu-driven clicking game.
>
> Phases 1–4 built the "body" of the nation: the deterministic Stock-Flow Consistent (SFC) economy (`src/hard_layer/`) and the temporary deterministic political skeleton (`src/soft_layer/`).
> **Phases 5, 6, and 7 build the "brain": the LLM-driven DMaster, Stanford *Smallville*-style generative stakeholder agents with persistent semantic memory, natural-language lawmaking, and live conversational politics**—all safely connected to the Hard Layer via [`ClampedBridgeEngine`](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/src/hard_layer/clamped_bridge.py).

---

## Executive Diagnosis: Transitioning from the Phase 3–4 Deterministic Proxy to True LLM Statecraft

Right now, [`src/soft_layer/engine.py`](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/src/soft_layer/engine.py) explicitly notes at the top of the file:
> *"This is deliberately not an LLM imitation. It is the inexpensive always-on political proxy... A future conversational DMaster can call the same actions and must still use the Clamped Bridge for economic effects."*

Because of that temporary proxy, the player currently interacts with politics by:
- Picking from a static dropdown of 7 pre-coded bills (`BILL_CATALOG`).
- Clicking one of 3 static buttons (`"listen"`, `"conciliate"`, `"pressure"`) to "meet" a stakeholder without ever speaking a word to them.
- Reading pre-formatted string templates (`f"The rolling deficit is {deficit}%..."`) in the inbox and press feed.

**That ends in Phase 5.** In the next phases, the player governs through **natural language, persuasion, duplicity, and free-form legislative drafting**, orchestrated by a **Single-Backbone Prefix-Cached LLM Engine (`src/dmaster/`)**.

```mermaid
flowchart TD
    Player["Player (Natural Language Chat, Free-Form Bills, Live Speeches)"]

    subgraph DMaster["The LLM 'DMaster' Layer (src/dmaster/)"]
        Client["Prefix-Cached Structured LLM Client (Gemini / OpenAI / Local)"]
        Router["Semantic & State Gating Router (Wakes Top 3-6 Micro-Agents)"]
        Proxies["3 Monthly Batch Proxy LLM Calls (World Pulse, Routine Polity, Collective Psyche)"]
        Swarms["8 Dialectical MoE Swarms (75+ Versioned Micro-Agent Prompts)"]
        Hydrator["Smallville-Style Agent Hydrator (Episodic Memory + Persona + Red Lines)"]
    end

    subgraph SoftLayer["The Soft Layer (25 Generative Stakeholders & 350-Seat Cortes)"]
        Memory["Persistent Semantic Memory Ledger (Promises, Betrayals, Transcripts)"]
        Chat["Multi-Turn Conversational Meetings, Cabinet Sessions & TV Interviews"]
        Cortes["Parliamentary Whip, Amendments, PGE Budget Vote & Censure"]
    end

    subgraph Guardrail["Anti-Explosion Guardrail"]
        Bridge["ClampedBridgeEngine (Strict Pydantic JSON Enums & Lag Curves)"]
    end

    HardLayer["HardLayerEngine (Deterministic SFC Macro Economy)"]

    Player <-->|"Live Dialogue / Draft Text"| Hydrator & Router
    Client --> Router & Proxies & Swarms & Hydrator
    Hydrator <--> Memory & Chat
    Swarms -->|"Validated JSON Payloads"| Bridge
    Cortes -->|"Enacted Laws & PGE"| Bridge
    Bridge -->|"Bounded Deltas"| HardLayer
    HardLayer -->|"Macro State Deltas"| Proxies
```

---

## Phase 5: The LLM "DMaster" Core, 3 Batch Proxy Engines & Natural-Language Lawmaking

**Objective:** Build the `src/dmaster/` package, connect the LLM backbone with strict Pydantic structured outputs (`response_schema`), replace static template strings with the **3 Monthly Batch Proxy LLM Calls** (Section 5.2), and replace the static 7-bill menu with **Free-Form Natural-Language Legislative Drafting** routed through the **8 Dialectical MoE Swarms** (Section 5.3 & 5.4).

### 5.1 The Prefix-Cached Structured LLM Client (`src/dmaster/llm_client.py`)
To make an LLM-driven game fast, cheap, and deterministic in its data contracts:
- **Unified Provider Interface (`LLMClient`):**
  - Supports **Google Gemini API (`gemini-2.5-flash` / `gemini-2.5-pro`)** as the primary fast structured-output backbone, plus OpenAI-compatible / local Ollama endpoints via environment config (`GEMINI_API_KEY`, `DMASTER_MODEL`).
  - Includes a `ReplayMockLLMClient` fallback exclusively for CI/unit tests so automated test suites can test the exact Pydantic schemas offline in milliseconds without burning API credits.
- **Frozen System-Prefix Caching (Section 5.1):**
  - Construct a canonical, frozen **System Prefix** containing:
    1. The constitutional rules of the Spain-archetype Eurozone member state.
    2. The complete directory of 25 stakeholders (roles, factions, red lines).
    3. The exact definitions of all `TargetVariable`, `ImpactTier`, `LagArchetype`, and `DiagnosticChannel` enums from [`src/hard_layer/clamped_bridge.py`](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/src/hard_layer/clamped_bridge.py).
  - Because this prefix never changes across calls, prefix caching cuts input token latency and cost by $>80\%$.
- **Strict Pydantic Structured Output Enforcement:**
  - Every LLM call passes a `pydantic.BaseModel` schema (`extra="forbid"`) and validates the response before it touches game state.

### 5.2 Replacing Hardcoded Templates with the 3 Monthly Batch Proxy LLM Calls (`src/dmaster/proxies.py`)
During `Campaign.step_month()`, replace the hardcoded string generators in [`PoliticalEngine`](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/src/soft_layer/engine.py) with the **Three Batch Proxy LLM Calls** defined in Section 5.2 of the Master Specification:

1. **`Proxy_World_Pulse` (The Dormant Stakeholder Ventriloquist):**
   - **Input:** Compact JSON diff of `MacroState` ($t-1 \to t$), active laws, and the 25 stakeholders' current `trust_score`, `ideological_satisfaction`, `red_lines`, and recent `memory` entries.
   - **Structured Output (`WorldPulseOutput`):**
     - Contextual `ideological_satisfaction` nudges (clamped to $[-15, +15]$ per month) with a 1-sentence internal thought per shifted actor.
     - Selects the **3–5 most agitated or opportunistic stakeholders** this month and writes authentic, in-character **Stakeholder Correspondence Inbox** letters (`INQUIRY`, `EARLY_ANXIETY`, `PARTNERSHIP_PITCH`, or `ULTIMATUM`) referencing actual numbers from the economy and past promises from their memory ledger.
2. **`Proxy_Routine_Polity` (The Background State, *Sesión de Control* & 4-Outlet Press Synthesizer):**
   - **Input:** Monthly macro deltas, pending bills, recent leaks, and active `DiegeticDiagnosticClue` items.
   - **Structured Output (`RoutinePolityOutput`):**
     - Generates **4 distinct ideological newspaper front pages** (*The Financial & Market Daily*, *The Establishment Center-Left Daily*, *The Conservative / Business Daily*, *The Populist Broadcast & Social Feed*) with sharp, distinct editorial voices rather than canned templates.
     - Generates 1–2 **Autonomous Minor Ministerial Regulations** processed in the background by the ministries (which the player can approve or veto via the Chief of Staff).
     - Summarizes the monthly congressional *Sesión de Control* exchange.
     - Writes the **Chief of Staff (*Jefe de Gabinete*) Elena Navarro's Monthly Executive Dossier** in her voice, synthesizing macro anomalies and political dangers.
3. **`Proxy_Collective_Psyche` (The Expectations & Polling Sweeper):**
   - **Input:** Headline vs. cohort-specific CPI ($\pi_{c,t}$), unemployment, media framing, and government rhetoric vs. reality.
   - **Structured Output (`CollectivePsycheOutput`):**
     - Outputs bounded enum shifts in forward-looking market expectations (`EXPECTED_INFLATION_NUDGE`, `EXPECTED_DEFICIT_NUDGE`) and cohort-specific *Barómetro CIS* polling shifts based on narrative credibility.

### 5.3 The Sparse Gating Router & The 8 Dialectical MoE Swarms (`src/dmaster/router.py` & `swarms.py`)
Implement the **Single-Backbone Extrinsic MoE** from Section 5.3:
- **Versioned Micro-Agent Prompt Registry (`src/dmaster/prompts/`):**
  - Define the structured system instructions and domain triggers for the **8 Specialized MoE Swarms**:
    1. **Cobra Effect & Arbitrage Swarm** (`Agent_Cobra_Subsidy_Capture`, `Agent_Cobra_Supply_Freeze`, `Agent_Shadow_Hustler`, `Agent_Contract_Looper`, etc.)
    2. **Synergy, Pact & Competence Swarm** (`Agent_Tripartite_Pact`, `Agent_Trust_Dividend`, `Agent_State_Capacity_Multiplier`, etc.)
    3. **Temporal Clash & J-Curve Swarm** (`Agent_Pain_Frontloader`, `Agent_Sugar_High_Decay`, `Agent_Lag_Architect`, `Agent_Fiscal_Cliff_Architect`)
    4. **Weberian Bureaucracy & Territorial Swarm** (`Agent_Ministerial_SlowWalk`, `Agent_Autonomous_Community_Friction`, `Agent_Inspection_Bottleneck`)
    5. **Machiavelian Intra-Party & Congress Swarm** (`Agent_Baron_Technocrat`, `Agent_Baron_OldGuard`, `Agent_Baron_Regional`, `Agent_Backstab_Leaker`, `Agent_Cabinet_Crisis`)
    6. **Corporatist, Oligarch & Street Power Swarm** (`Agent_Oligarch_Retaliation`, `Agent_Union_Dualism`, `Agent_Street_Escalation`)
    7. **Eurozone, Vigilante & Geopolitical Swarm** (`Agent_Bond_Vigilante`, `Agent_ECB_Council`, `Agent_Brussels_Rulebook`, `Agent_Geopolitical_Squeeze`)
    8. **Narrative Warfare, Constitutional & Pacing Swarm** (`Agent_Hypocrisy_Inquisitor`, `Agent_Constitutional_Guardrail`, `Agent_Dramaturg`, `Agent_Legacy_Historian`)
- **The Sparse Gating Router (`GatingRouter.route()`):**
  - Whenever the player drafts a bill, issues a *Real Decreto-Ley*, or finishes a high-stakes negotiation, the Router inspects the policy text + current `MacroState` (especially State Capacity $\Xi_t$, Regional Execution $\eta_{reg,t}$, and Stakeholder Trust) and wakes up **only the 3 to 6 relevant micro-agent personas** in a single batched structured LLM call.
  - **Symmetric Dialectical Activation:** The Router explicitly passes the current level of State Capacity ($\Xi_t$), ministerial alignment, and coalition pacts into the Swarm prompt context. If the player drafts a sloppy rent freeze with low $\Xi_t$ and hostile regional barons, `Agent_Cobra_Supply_Freeze` and `Agent_Autonomous_Community_Friction` emit negative `ClampedPolicyPayload` schedules and `DiegeticDiagnosticClue` warnings. If the player sequences it with a regional housing compact and high $\Xi_t$, `Agent_State_Capacity_Multiplier` and `Agent_Tripartite_Pact` activate instead!

### 5.4 Free-Form Natural-Language Legislative Drafting Desk (`src/dmaster/drafting.py`)
Transform legislation from a 7-item dropdown into a true **Natural-Language Legislative Drafting Desk**:
- **How It Works:**
  - The player can still pick from a expanded library of **Template Bills** as starting points, **OR** type any free-form bill or emergency decree in natural language (e.g., *"Ley de Vivienda Joven y Rehabilitación Urbana: establish a 0%-interest ICO mortgage guarantee for buyers under 35, tax empty apartments owned by large funds at 3%, and transfer €1.2Bn to Autonomous Communities that fast-track social housing permits"*).
  - **Step 1 — Chief of Staff & Ministry Pre-Drafting Review (`POST /api/dmaster/bill/analyze`):**
    - Before introducing the bill, the DMaster LLM parses the natural-language text into a structured `DraftedBillAnalysis` Pydantic model:
      - **Statutory Fiscal Lever Deltas** (if the bill explicitly changes a tax rate, minimum wage, or spending line).
      - **Activated MoE Swarm Micro-Agents & Clamped Bridge Payloads** (`List[ClampedPolicyPayload]`, strictly validated against `TargetVariable`, `ImpactTier`, `LagArchetype`, and `DiegeticDiagnosticClue`).
      - **Parliamentary Bloc Alignment Scores** (`Dict[str, float]` across the 5 blocs in the 350-seat Congress) and **Stakeholder Reactions** (who loves it, whose red lines are crossed, and what amendments party barons demand).
      - **Constitutional Court Risk Assessment** (`Agent_Constitutional_Guardrail` evaluates whether using a *Real Decreto-Ley* for this text violates Spain's *"extraordinary and urgent necessity"* requirement or invades regional competencies).
  - **Step 2 — Natural-Language Amendments & Bargaining (`POST /api/dmaster/bill/amend`):**
    - While an Ordinary Bill is in Congress (`IN_PARLIAMENT` during the 3-month window), the player can edit the bill text or accept natural-language amendments proposed by `regional_baron`, `oldguard_baron`, or opposition blocs. The DMaster re-evaluates the amended text, updating the `ClampedPolicyPayload` schedules and shifting the 350-seat whip count in real time!

---

## Phase 6: Stanford *Smallville*-Style Conversational Agents, Persistent Memory & Political Duplicity

**Objective:** Replace the 1-click `"listen / conciliate / pressure"` buttons with **live multi-turn natural-language conversations** with all 25 stakeholders, backed by a **Smallville-style Persistent Semantic Memory & Reflection Stream**, **Hypocrisy Detection**, and **Live Debate / Interview Sessions**.

### 6.1 The Smallville-Style Persistent Memory & Reflection Ledger (`src/dmaster/memory.py`)
In **[Brain Dump.md](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Brain%20Dump.md)**, you wrote:
> *"A robust memory system must exist, but it must be efficient. If simulating a presidential term, a cabinet member has to remember 2 years later that you promised him help to become governor of his state."*

We upgrade `StakeholderState.memory` from a flat list of strings to a **3-Tier Smallville Memory Architecture**:
1. **Episodic Memory Stream (`EpisodicMemory`):**
   - Stores every private meeting transcript summary, explicit promise, threat, bill betrayal, and correspondence exchange with a timestamp (`month`), `importance_score` ($1\text{–}10$), `tags` (e.g., `["budget", "pensions", "promise"]`), and `verifiable_commitment` (optional machine-checkable condition).
2. **Memory Retrieval Function (`retrieve_relevant_memories(actor, query_context, current_month)`):**
   - Scores memories by **Recency + Importance + Relevance (Keyword/Semantic overlap + Unresolved Promises)** so that whenever an agent is hydrated for a conversation in Month 36, their top 8 most salient memories (including a promise made in Month 4!) are injected directly into their LLM prompt.
3. **Periodic Agent Reflection & Commitment Verification (`reflect_and_verify()`):**
   - When the player makes a promise in natural language during a meeting, the DMaster extracts a structured `ExtractedCommitment`:
     - Both a **semantic description** (e.g., *"Promised Jon Aguirre to protect regional infrastructure funding and consult him before any fiscal consolidation"*) AND, where applicable, a **machine-verifiable rule** (`target_variable`, `operator`, `threshold`, `due_month`).
   - Every month, the engine checks both machine rules and passes active open promises to `Proxy_World_Pulse`. If the player breaks their word, the stakeholder's memory logs a high-importance `BETRAYAL` node ($10/10$ importance) that they will explicitly throw back in the player's face in future meetings and leak to the press.

### 6.2 On-Demand Conversational Agent Hydration (`src/dmaster/dialogue.py`)
When the player opens a meeting with any of the 25 stakeholders (or schedules a **Multi-Actor Summit**, such as a Tripartite Pact meeting with `industrial_unions`, `service_unions`, and `employers`, or a **Cabinet Meeting** with the 5 Ministers):
- **Endpoint: `POST /api/dmaster/meeting/message`**
- **How the Hydrated Agent Responds:**
  - The LLM hydrates the stakeholder using:
    1. Their persona, biography, speaking style, faction, and `red_lines`.
    2. Their current `trust_score`, `ideological_satisfaction`, and `leak_propensity`.
    3. Their retrieved **Smallville Episodic Memories** (past meetings, kept/broken promises, grudges).
    4. Real-time domain data from `MacroState` (e.g., `bank_chair` Beatriz Cifuentes cites exact `bank_car_ratio`, `bank_npl_ratio`, and `sovereign_spread_bps`; `housing_movement` Irene Vargas cites exact `market_rent_index` and Cohort 2 disposable income; `central_banker` Henrik Weiss cites exact `ez_inflation_annual` and the Taylor Rule).
    5. Any hidden **Diegetic Diagnostic Clues** in their sector (so interrogating a minister or union boss face-to-face reveals *why* a law is being slow-walked or evaded!).
  - **Structured Turn Output (`DialogueTurnOutput`):**
    - `spoken_reply`: The stakeholder's natural-language dialogue response.
    - `inner_monologue`: (Optional debug/insight toggle or Chief of Staff body-language reading, e.g., *"Elena whispers: Rovira is bluffing on the abstention, but he will leak to the press if you push him harder."*).
    - `trust_delta` $\in [-15, +15]$ and `satisfaction_delta` $\in [-15, +15]$ based on the player's persuasiveness, respect for red lines, or concessions.
    - `bloc_support_delta`: Immediate shift in parliamentary vote support if a deal is struck.
    - `extracted_commitments`: Any new promises the player just made in the conversation!
    - `leak_triggered`: Boolean evaluated by `Agent_Backstab_Leaker` if the player threatened them or proposed a cynical backroom deal while `leak_propensity` is high.

### 6.3 Public Rhetoric vs. Backroom Reality: Media Interviews, Press Conferences & `Agent_Hypocrisy_Inquisitor`
In **[Full Philosophy of the Game.md](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Full%20Philosophy%20of%20the%20Game.md)**, you highlighted:
> *"Gameplay thrives on the tension between what you say on television and what you negotiate behind closed doors. Promising voters you will protect social spending while quietly assuring creditors of fiscal austerity creates high-stakes political drama when leaks occur."*

We implement this exact loop:
- **Live 1-on-1 Media Interviews & Press Conferences (`POST /api/dmaster/media/interview`):**
  - Any of the 4 media outlets can invite the Prime Minister for a live 3-question interview, or the player can call an **Official Executive Statement / Press Conference** to calm bond markets or rally voters.
  - The journalist LLM asks pointed questions based on current crises, recent leaks, or pending bills.
  - The player answers in natural language.
- **`Agent_Hypocrisy_Inquisitor` (Cross-Checking Public TV vs. Private Transcripts):**
  - Every time the player speaks in a public interview or congressional *Sesión de Control*, `Agent_Hypocrisy_Inquisitor` receives:
    1. The player's public statement.
    2. The private `EpisodicMemory` transcripts and `ExtractedCommitment` logs from recent closed-door stakeholder meetings.
  - If the player publicly pledges *"We will never touch pension indexation or cut healthcare"* while having privately promised `brussels` or `technocrat_baron` a fiscal consolidation freeze, `Agent_Hypocrisy_Inquisitor` flags a **Contradiction / Hypocrisy Risk**!
  - If any witness in the private meeting leaks (based on `leak_propensity`), an explosive investigative headline drops comparing the private transcript against the TV interview—shattering `trust_score`, `institutional_legitimacy`, and `Credibility_t`.

---

## Phase 7: Full Constitutional Drama, The Q4 PGE Budget War, Scenarios & Executive UI

**Objective:** Connect the LLM DMaster and Conversational Soft Layer to the full Spanish constitutional calendar (Section 4.3 & 4.4), close the sandbox budget slider loopholes, and upgrade the Web UI to showcase natural-language statecraft.

### 7.1 The Q4 *Presupuestos Generales del Estado* (PGE) Parliamentary War
Close the "tycoon slider" loophole in Campaign Mode while keeping the Economic Laboratory available for sandbox testing:
- **Constitutional Fiscal Lock Outside Q4:**
  - In Campaign Mode (`fiscal_sandbox_mode = False`), the player cannot arbitrarily slide tax rates or spending bars in Months $1\text{–}9$ with zero political friction.
  - Instead, baseline appropriations (`BUDGET_SPENDING_KEYS`) and tax brackets (`BUDGET_TAX_KEYS`) are negotiated during the **Q4 PGE Window (October–December)** and must pass a **350-seat Floor Vote in Congress** in Month 12!
  - Mid-year emergency tax or spending changes require issuing an **Emergency Decree (*Real Decreto-Ley*)** or passing a **Specific Ordinary Law**, which goes through the DMaster, costs Political Capital, and risks a Constitutional Court strike-down if `urgent_necessity` is lacking.
- **Negotiating the Budget with Party & Regional Barons:**
  - In October (Month 10, 22, 34, 46), the Economy Minister tables the draft PGE.
  - `PoliticalEngine.preview_budget_vote()` + `Agent_Baron_Regional` / `Agent_Baron_OldGuard` / `Agent_Baron_Technocrat` evaluate the proposed spending and tax numbers against each bloc's red lines.
  - To reach $176$ votes in the 350-seat Congress ($132$ `government_core` + $38$ `regional_allies` = $170$, still needing $6+$ votes or abstentions from `left_opposition` or `liberal_opposition`), the player must open **Conversational Budget Negotiations** with `regional_baron` (Jon Aguirre), `left_opposition` unions, or `liberal_opposition` employers, trading budget lines or legislative promises for their votes.
  - If the December vote fails ($<176$ Ayes), **Constitutional Prorogation (*Prórroga Presupuestaria*)** triggers automatically in January.

### 7.2 High-Stakes Constitutional Mechanics
All orchestrated by the DMaster and playable in natural language:
1. **Cabinet Reshuffles (*Crisis de Gobierno*) & Ministerial Slow-Walking:**
   - Alienated ministers (`ideological_satisfaction < -15`) trigger `Agent_Ministerial_SlowWalk` (delaying/attenuating laws in their portfolio and leaking to the press).
   - The player can summon a minister to fire them or execute a full **Cabinet Reshuffle**, choosing faction replacements and managing the political fallout via `Agent_Cabinet_Crisis`.
2. **Ministerial Audits (`POST /api/dmaster/audit`):**
   - Order Chief of Staff Elena Navarro and the Interior/Economy ministry to audit a sector or law. Generates a detailed diegetic audit report uncovering active `Cobra Effect` loopholes, shadow economy evasion, or regional boycotts.
3. **Live *Sesión de Control* Floor Debates (`POST /api/dmaster/parliament/debate`):**
   - Step onto the floor of the *Congreso de los Diputados* to debate Opposition Leader `Javier de la Cruz` live in natural language. `Proxy_Collective_Psyche` and the Parliamentary Sub-Agent score the exchange, shifting party morale (`government_cohesion`) and voter polling.
4. **Constructive Vote of No Confidence (*Moción de Censura Constructiva*) & Snap Elections (*Adelanto Electoral*):**
   - If all three party wings or coalition allies revolt simultaneously during a crisis, rival barons and the opposition table a *Moción de Censura*, giving the player 1 month of frantic backroom negotiations to save the government.
   - Conversely, after Month 12, the player can dissolve Cortes and call a **Snap Election** at any time.
5. **The `Agent_Legacy_Historian` End-of-Term Chapter:**
   - At Month 48 (or after a Snap Election / Censure), alongside the quantitative legacy scores, `Agent_Legacy_Historian` writes a multi-page **Historical Chapter** analyzing the player's era, the structural paradigm left behind, the promises kept and broken, and how future generations remember their presidency.

### 7.3 Executive Decision Room UI Upgrades (`src/web/index.html`)
Upgrade the frontend interface to put LLM conversation and natural-language lawmaking front and center (still with zero external CDN dependencies):
1. **Interactive Chat & Negotiation Room (Modal / Drawer):**
   - Clicking any of the 25 stakeholders opens a rich **1-on-1 (or Multi-Actor Summit) Conversational Interface**:
     - Left pane: Stakeholder portrait/badge, faction, live `trust_score` & `ideological_satisfaction` gauges, known `red_lines`, and their **Memory Ledger** (showing past promises, deadlines, and grudges).
     - Center pane: Live multi-turn natural-language chat transcript with Chief of Staff Elena Navarro's real-time tactical whispers/coaching and quick-prompt suggestions (for players who want a fast 1-click conversational option alongside free-form typing).
2. **Natural-Language Legislative Drafting & Amendment Studio:**
   - A dedicated drafting studio where players can write custom bill text (or customize a template bill), click **"Run Chief of Staff & Constitutional Pre-Check"** to see the DMaster's predicted `ClampedPolicyPayload` schedules, activated MoE Swarms, Constitutional Court risk, and 350-seat whip preview, and negotiate amendments.
3. **Live Floor Debate & TV Interview Studio:**
   - Interactive dialogue view for *Sesión de Control* floor clashes with the Opposition Leader and 1-on-1 newspaper/TV interviews.
4. **4 Starting Crisis Scenarios & Timeline Branching:**
   - Selectable starting scenarios on Reset (*The Fragile Majority*, *The Autumn Energy Shock*, *On the Brink of the Troika*, *The Minority Parliament*) plus **Save/Bookmark Timeline Branching** to compare counterfactual choices in `/explorer`.

---

## Sequenced Implementation Roadmap for Gemini Flash

To allow Gemini Flash to implement this cleanly and verifiable step-by-step, the work is divided into **three self-contained sprints**:

### Sprint 1: `src/dmaster/` Core, Prefix-Cached LLM Client, 3 Batch Proxies & Natural-Language Bill Drafting
- [ ] **1.1 (`src/dmaster/llm_client.py`):** Implement `LLMClient` supporting Gemini API (`google-genai` / REST structured JSON outputs) + OpenAI/Ollama fallback + `DeterministicFallbackClient` so all unit tests run both offline and with live LLM keys. Build the frozen **System Prefix** for prefix caching.
- [ ] **1.2 (`src/dmaster/router.py` & `src/dmaster/swarms.py`):** Implement the **Sparse Gating Router** and the **8 Dialectical MoE Swarms** outputting validated `ClampedPolicyPayload` and `DiegeticDiagnosticClue` objects (`extra="forbid"`).
- [ ] **1.3 (`src/dmaster/proxies.py`):** Implement `Proxy_World_Pulse`, `Proxy_Routine_Polity`, and `Proxy_Collective_Psyche` to generate dynamic in-character correspondence, 4-outlet press headlines, minor regulations, and Chief of Staff briefings during `Campaign.step_month()`.
- [ ] **1.4 (`src/dmaster/drafting.py`):** Implement free-form **Natural-Language Bill & Decree Drafting** (`analyze_custom_bill`, `introduce_custom_bill`, `amend_bill_in_committee`) that translates natural-language legislation into `ClampedPolicyPayload` schedules and bloc vote alignments.
- [ ] **1.5 (`tests/test_phase5_dmaster_and_drafting.py`):** Automated test suite verifying schema validation, Clamped Bridge safety on arbitrary LLM outputs, dialectical swarm activation (Cobra effect vs. Synergy pact), and custom bill enactment/annulment.

### Sprint 2: Smallville Persistent Memory, Live Stakeholder Conversations, Interviews & Hypocrisy Engine
- [ ] **2.1 (`src/dmaster/memory.py` & `src/soft_layer/state.py`):** Upgrade stakeholder memory to the **Smallville Episodic Memory & Commitment Ledger** (`importance_score`, recency/relevance retrieval, `ExtractedCommitment` verification).
- [ ] **2.2 (`src/dmaster/dialogue.py`):** Implement multi-turn **Conversational Stakeholder Meetings** (`/api/dmaster/meeting/chat`), **Multi-Actor Summits**, **Live Media Interviews** (`/api/dmaster/media/interview`), and **Live *Sesión de Control* Debates** (`/api/dmaster/parliament/debate`).
- [ ] **2.3 (`src/dmaster/swarms.py` - `Agent_Hypocrisy_Inquisitor`):** Cross-check public interview/debate transcripts against private meeting memories and commitments to trigger investigative hypocrisy leaks.
- [ ] **2.4 (`tests/test_phase6_dialogue_and_memory.py`):** Verify multi-turn memory retrieval across 24+ months, automatic promise extraction/violation penalties, and hypocrisy leak triggers.

### Sprint 3: Q4 PGE Parliamentary Vote, Constitutional Crises, Executive UI & Starting Scenarios
- [ ] **3.1 (`src/soft_layer/engine.py` & `src/hard_layer/budget.py`):** Wire the **December PGE 350-Seat Parliamentary Vote** (disabling free mid-year budget slider edits in Campaign mode and triggering automatic January Constitutional Prorogation if Congress rejects the budget).
- [ ] **3.2 (`src/soft_layer/engine.py`):** Add **Cabinet Reshuffles (*Crisis de Gobierno*)**, **Ministerial Slow-Walking & Audits**, **Constructive Vote of No Confidence (*Moción de Censura Constructiva*)**, **Snap Elections (*Adelanto Electoral*)**, and **`Agent_Legacy_Historian`** end-of-term narrative synthesis.
- [ ] **3.3 (`src/game/scenarios.py` & `src/web/index.html`):** Add the 4 starting crisis scenarios, campaign bookmark branching, and build the **Interactive Conversational Meeting Drawer**, **Natural-Language Bill Studio**, and **Debate/Interview UI** in `index.html`.
- [ ] **3.4 (`tests/test_phase7_constitutional_campaign.py`):** End-to-end 48-month campaign verification across all 4 scenarios.
