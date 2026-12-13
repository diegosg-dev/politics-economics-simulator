# The Constrained Executive

A political-economy simulator of a Eurozone member state (Spain archetype). You
play the Prime Minister for a 48-month term. A deterministic stock-flow-consistent
economy runs underneath a political world of stakeholders, a 350-seat parliament,
the press and an LLM "DMaster". The game is about governing under constraints, not
about being a tycoon god (see [the design philosophy](docs/references/Full%20Philosophy%20of%20the%20Game.md)).

## Quick start

```bash
pip install -e ".[dev]"            # numpy, pydantic, fastapi, uvicorn (+ pytest, httpx, ruff)
uvicorn src.web.app:app --reload   # dashboard at http://127.0.0.1:8000, data explorer at /explorer
python -m pytest                   # full offline suite, ~10 s
python -m src.hard_layer.sandbox   # headless economy + budget verification printout
```

**LLM (optional).** Set `GEMINI_API_KEY` (or `GOOGLE_API_KEY`) to make the DMaster
use Gemini. You can pick the model with `DMASTER_MODEL`. Without a key, every DMaster call
falls back to a deterministic, state-dependent generator, so the game is fully
playable offline. `DMASTER_FORCE_OFFLINE=1` forces the fallback (tests set it).

## Architecture

```
            ┌──────────────────────── src/web ────────────────────────┐
            │ app.py: FastAPI transport (validate → command → serialize)│
            │ data_catalog.py: 514 audited series for the Data Explorer │
            └───────────────────────────┬──────────────────────────────┘
                                        │ calls
                         ┌──────────── src/game ────────────┐
                         │ Campaign: owns both engines,      │
                         │   monthly ordering, bookmarks,    │
                         │   cross-layer commands            │
                         │ levers.py: player lever registry  │
                         │ scenarios.py: crisis start states │
                         └───────┬─────────────────┬────────┘
                                 │                 │
         ┌──── src/soft_layer ───┴──┐        ┌─────┴──── src/hard_layer ────────┐
         │ PoliticalEngine:          │ bounded│ HardLayerEngine: SFC economy      │
         │  stakeholders, blocs,     │ inputs │  (cohorts, 7 sectors, Leontief,   │
         │  bills/decrees, press,    ├───────►│  labour, housing, banking, fiscal)│
         │  promises, censure,       │        │ AutomaticBudgetEngine: PGE cycle, │
         │  elections                │payloads│  prorogation, Troika              │
         │                           ├───────►│ ClampedBridgeEngine: the ONLY way │
         └────────────┬──────────────┘        │  qualitative policy moves numbers │
                      │ uses                  └───────────────────────────────────┘
              ┌───────┴──────── src/dmaster ───────┐
              │ LLM client + deterministic fallbacks│
              │ drafting (free-text bills), dialogue,│
              │ proxies (inbox/press), swarms, memory│
              └─────────────────────────────────────┘
```

### The monthly tick (`Campaign.step_month`)

1. `PoliticalEngine.prepare_month`: due votes and court annulments, the December PGE vote, then
   bounded institutional inputs (strike disruption, regional execution, credibility, business confidence).
2. `HardLayerEngine.step_month`: budget regime → Clamped Bridge offsets → exogenous shocks →
   pipelines → labour → credit → production → housing → prices → incomes → demographics →
   households → fiscal/debt → banking → per-capita metrics → cohort polling.
3. `PoliticalEngine.finalize_month`: stakeholders, parliament, promises, inbox and press (via
   DMaster proxies), briefing, censure check and the election at month 48.

The campaign ends at the election (month 48) or when a constructive censure motion succeeds.
After that `Campaign.step_month` raises and the API answers `409`. The legacy assessment is final.

### Political rules worth knowing

- **The PGE is decided by Congress.** The draft appears in October. Player lever changes made from October
  to December are the negotiation (`preview_budget_vote` compares them with the fallback baseline). The
  350-seat vote runs on the December tick, before the Hard Layer's sandbox `auto_approve`. A defeated or
  withdrawn budget means prorogation in January. The player can whip the vote once per budget but cannot approve it.
- **Decree-laws need convalidation.** They take effect immediately, but Congress votes on them the next
  month. If that vote fails, the decree is `DEROGATED` and its bridge schedules are revoked. Separately,
  the Constitutional Court can annul a decree that lacks urgent necessity.
- **Drafted bills use their own bloc alignment** (`BillState.alignment`). Every drafting analysis passes
  through `sanitize_analysis`: the route is the player's, cost, controversy and alignment are bounded, and
  there are at most 4 payloads, one per target.
- **Conversations have diminishing returns.** Turns with the same actor in one month weigh 1, ½, ¼, then
  0. Bloc support moves only on the first turn. Commitments are recorded only against whitelisted fiscal
  parameters (`VERIFIABLE_COMMITMENT_KEYS`), with bounded thresholds and deadlines, and are checked
  `at_least` or `at_most` when they fall due. Capital can't buy them off: `honor_promise` only settles
  informal assurances.
- **The inbox** accepts letters from known actors only, at most one open letter per sender. Letters left
  unanswered for 3 months cost a little trust.

### Core invariants

- **Anti-explosion bridge.** Politics and the LLM never write raw numbers into the economy. They
  emit `ClampedPolicyPayload`s (target × impact tier × lag archetype). `ClampedBridgeEngine` turns
  these into lag-weighted offsets, clamped per target. Bill payload ids are `"<bill_id>:<suffix>"`,
  so `revoke_policy(bill_id)` can withdraw them.
- **Generated output is clamped.** LLM dialogue deltas are bounded (`MAX_DIALOGUE_DELTA` in
  `soft_layer/engine.py`) before they touch political state.
- **One memory ledger.** `StakeholderState.memory` (`MemoryEntry`) is the source of truth.
  `dmaster.memory.episodic_view` is a read-only projection used for LLM retrieval.
- **Determinism.** Each engine owns a seeded RNG. Bookmarks deep-copy both engines, so a restored
  branch replays identically.
- **Units.** Real values are in t=0 constant EUR. Nominal values are in current EUR. Flows are EUR bn per month
  unless a name says otherwise (`_annual`, `_k`, `_eur`).

### Where things go

| You want to…                              | Edit                                                     |
|-------------------------------------------|----------------------------------------------------------|
| change an economic equation               | `src/hard_layer/engine.py` (state fields in `state.py`)   |
| add a policy effect the LLM/bills can use | `TargetVariable` + bounds in `clamped_bridge.py`, then read the offset in `engine.py` |
| add a catalogue bill                      | `BILL_CATALOG` in `src/soft_layer/catalog.py`             |
| add a stakeholder / bloc                  | `create_initial_political_state` in `catalog.py`          |
| add a player lever                        | `src/game/levers.py` (the API request model is generated from it) |
| add a cross-layer player command          | `Campaign` method → thin endpoint in `src/web/app.py`     |
| add a chartable series                    | `build_catalog` in `src/web/data_catalog.py`              |
| change LLM behaviour                      | `src/dmaster/*` (always keep a deterministic `fallback_fn`) |

## Known gaps

- **Fiscal baseline.** With no player input the general budget runs a small surplus for the first
  ~18 months, while the Social Security deficit drains La Hucha. The spread equation was calibrated
  for an expected deficit of about 2%, so in the baseline the spread sits at its 35 bp floor.
  Fiscal stress only appears through scenarios (`sovereign_spread_crisis`) or player choices.
  Recalibrating the revenue and spending levels is a hard-layer task, and it would shift the
  `test_phase1_*` baselines.
- `GatingRouter`/`DialecticalSwarmEngine` and `evaluate_public_hypocrisy` are implemented and tested
  but not yet called from the game loop.
- The web server holds one in-process session (single player).

## Documentation

See [`docs/README.md`](docs/README.md): the v3.0 master specification, the Phase 5–7 plan, the
design philosophy and archived notes.
