# Next phase plan — playable political vertical slice

## Goal
Turn the proven economic sandbox into a constrained-executive game loop while preserving every existing accounting invariant and keeping the game fast, offline, and deterministic for a given seed.

## 1. Separate the layers
- Keep the SFC economy and annual budget engine unchanged except for explicit inputs from politics.
- Add a deterministic **Soft Layer** for stakeholders, persistent memories, political capital, coalition cohesion, parliament, legislation, correspondence, and four-outlet media.
- Add a small **Campaign orchestrator** that advances economy and politics together; keep FastAPI as a thin transport layer.

## 2. Make statecraft consequential
- Model bounded monthly dynamics for trust, satisfaction, political-capital recovery/spending, cohesion, and approval.
- Add ordinary bills with a three-month legislative path and emergency decrees with immediate effects but institutional-risk costs.
- Resolve 350-seat votes from bloc discipline, faction support, lobbying, and political capital; register enacted measures only through the existing clamped bridge.
- Generate stakeholder reactions, union strike pressure, regional friction, market credibility, news, and monthly briefings from actual economic and political state.
- Add a 48-month election and a multi-dimensional legacy assessment rather than a single high score.

## 3. Improve playability and UI
- Add an executive briefing, political KPI cards, government/stakeholder view, parliament vote controls, bill scheduler, correspondence actions, and live press feed.
- Add lightweight SVG trend charts and clearer risk/status cues without external frontend dependencies.
- Keep the detailed economic laboratory available below the playable executive workspace.

## 4. Verify
- Test bounded political dynamics, memory and negotiations, vote discipline, bill/decrees, clamped economic effects, month-48 election results, reset determinism, and API round trips.
- Run the full old and new test suites plus a deterministic 48-month campaign smoke test.

## Implementation status — complete
- **Hard Layer:** unchanged SFC economy, plus `ClampedBridgeEngine.revoke_policy()` so courts can withdraw an annulled decree's schedules.
- **Soft Layer:** `src/soft_layer/state.py`, `catalog.py`, and `engine.py` implement 25 stakeholders, persistent memories, political capital, cohesion, a 350-seat parliament, seven bills, legal/decree review, correspondence, media, elections, and legacy.
- **Orchestration:** `src/game/campaign.py` fixes the monthly order: institutions → economy → society → election.
- **Interface:** `src/web/index.html` adds the Executive Decision Room, live vote hemicycle, bill cabinet, meetings/inbox, press monitor, SVG trend charts, election results, and legacy report while retaining the complete economic laboratory.
- **Verification:** 35 automated tests pass; Chrome headless end-to-end playthrough covers bill introduction, whip count, meetings, promises, enactment, 48-month election, and zero console exceptions.

## Phase 4 status — data, fiscal depth and economic depth
- **Data Explorer:** `/explorer` provides a 510-series audited registry, search, filters, presets, cohort/sector/bloc/stakeholder selectors, five transforms, charts, summary statistics, tables, CSV export/copy, and direct API access through `/api/data/*`.
- **Math rendering:** locally hosted MathJax now renders dashboard and explorer equations without any CDN dependency.
- **Automatic budget indexation:** each of the nine PGE programmes now has an explicit rule. Real service pressure can follow population, a cohort, GDP, GDP per capita, or wages; a separate cost premium affects nominal conversion only. Prorogation freezes real service growth. Rules are editable through the dashboard and `/api/budget/indexation`.
- **Fiscal quality measures:** primary balance, structural balance, weighted output gap and cyclically adjusted balance are now explicit fiscal state variables.
- **Income distribution:** disposable-income Gini, median/mean income, poverty and poverty-gap rates, Palma ratio, top/bottom income shares, housing overburden, mortgage stress, child poverty and elderly poverty are computed from cohort income mixtures.
- **Banking and credit:** bank loans, sovereign exposure, risk-weighted assets, equity, lending/funding rates, operating cost, write-offs, profit, net credit flow, credit demand, and a credit-supply index now feed back into corporate and household borrowing.
- **Verification:** 48 automated tests pass. Chrome headless tests cover the Data Explorer query flow, 510-series registry, MathJax rendering, indexation table and dashboard with zero console exceptions.
