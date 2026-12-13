# Working on The Constrained Executive

Read `README.md` first (architecture, tick order, invariants, "where things go").

## Commands
- Tests: `python -m pytest` (offline, deterministic; `tests/conftest.py` forces `DMASTER_FORCE_OFFLINE`).
- Lint: `python -m ruff check src tests`.
- Run: `uvicorn src.web.app:app --reload`.

## Rules
- Economic effects from politics or the LLM go through `ClampedPolicyPayload` + `ClampedBridgeEngine`.
  Never set `MacroState` numbers directly from generated output. Policy ids must start with `"<bill_id>:"`.
- `src/web/app.py` is transport only. Put game rules in `Campaign` (cross-layer), `PoliticalEngine`,
  `HardLayerEngine` or `AutomaticBudgetEngine`, and test them without HTTP.
- Every `CLIENT.generate_structured` call needs a deterministic `fallback_fn`.
- Clamp anything an LLM returns before it touches state.
- Engine state that lives outside the dataclasses (RNGs, rolling windows, matrices) is preserved by
  bookmarks only because `Campaign` deep-copies whole engines. Keep it that way.
- Layer dependencies: `hard_layer` imports nothing from the other layers. `soft_layer` and `dmaster`
  import each other's *state/models* (watch for import cycles). `game` sits above both, and `web` above `game`.
- Changing a calibrated equation can shift baselines checked in `tests/test_phase1_*`/`test_phase2_*`.
  Re-run the full suite and explain any tolerance change.
- When a new `TargetVariable` is added, wire it into `engine.py`. `TestBridgeWiring` fails otherwise.
