# Documentation & Specifications Index

Welcome to the **Politics & Economics Simulator: Mandate** documentation vault.

## Current parliamentary scenario

Mandate opens with Unión Cívica governing alone on 133 seats. Raíz Nacional supplied 52 investiture votes and holds no ministries. Alianza Social leads the opposition with 117 seats. The game has 14 fictional parties and 36 contacts. The [December 2026 group breakdown](https://es.wikipedia.org/wiki/XVI_legislatura_de_Espa%C3%B1a) informed the provisional seat totals. The cabinet, characters, and party agreements are fictional.

Ordinary bills and budgets pass when yes votes exceed no votes. A party opposes a bill below 45 support points, abstains from 45 to under 55, and backs it at 55 or above. Regional consultations affect one bill and reduce RN support. The election uses D’Hondt in 52 constituencies with illustrative vote weights and turnout proportional to seat count.

---

## 🏛️ Current Specifications & Architecture
* **[Master Architecture & Systems Specification (v3.0 Production)](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/specifications/master_architecture_systems_specification_v3.0.md)**:
  The complete, authoritative engineering and mathematical specification for the simulation. Covers the Tri-Layer Hybrid Architecture, the Hard Layer macroeconomic equations (SFC, Leontief, demographic cohorts, banking), the Soft Layer political engine (25 stakeholders, 350-seat parliament, bills, decrees, media), the Clamped Deterministic Translation Bridge, the Data Explorer (514 audited series), and the Phase 1–4 implementation audit.
* **[Phase 5–7 Engineering & Design Plan (LLM-First Statecraft)](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/specifications/phase5_to_7_implementation_plan.md)**:
  Actionable implementation blueprint for the next three phases: **Phase 5** (The LLM `src/dmaster/` Core, Prefix-Cached Structured Client, 3 Batch Proxy LLM Engines, 8 Dialectical MoE Swarms, and Free-Form Natural-Language Legislative Drafting), **Phase 6** (Stanford *Smallville*-Style Persistent Semantic Memory, Live Multi-Turn Stakeholder Conversations, TV Interviews, and `Agent_Hypocrisy_Inquisitor`), and **Phase 7** (The Q4 PGE Parliamentary Budget War, Cabinet Reshuffles, *Moción de Censura*, Snap Elections, 4 Crisis Scenarios, and Conversational UI Studio).
* *Root mirror:* **[master_architecture_systems_specification.md](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/master_architecture_systems_specification.md)**

---

## 📚 Game Design Philosophy & Historical Notes
* **[Full Philosophy of the Game](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Full%20Philosophy%20of%20the%20Game.md)**:
  Detailed manifesto outlining the core philosophy of *Tragic Realism*, rejecting the omnipotent "Tycoon God" paradigm in favor of the constrained executive facing time-horizon clashes and depleting political capital.
* **[Brain Dump](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/Brain%20Dump.md)**:
  Initial conceptual ideation on generative agent statecraft, Stanford Smallville inspirations, memory ledgers, and deterministic macroeconomic guardrails.
* **[Diagnostic Document (`diagnostic.pdf`)](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/references/diagnostic.pdf)**:
  Foundational technical and macroeconomic diagnostic reference material.

---

## 🗄️ Phasing & Archive Notes
* **[Phase 3 & Phase 4 Implementation Notes](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/archive/small_phase3_phase4_notes.md)**:
  Working notes detailing the development and verification milestones of the political vertical slice and Data Explorer / fiscal depth enhancements.
* **[Master Architecture Specification v2.1 (Archived)](file:///c:/Users/diego/projects/PoliticsEconomicsSimulator/docs/archive/master_architecture_systems_specification_v2.1.md)**:
  Previous specification snapshot prior to the completion of Phase 3 and Phase 4.

---

## 🧪 Verification & Test Suites
Run the full automated test suite (49 tests covering Phases 1 through 4) with:
```bash
python -m unittest discover tests
```
All tests run in ~4.6 seconds offline with zero CDN dependencies.
