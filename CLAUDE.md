# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project

Home Assistant custom integration (`energy_manager`, HACS custom repo) for solar home energy management: battery/PV/consumption sensors, Open-Meteo + pvlib forecast, a mode/strategy decision engine, and automatic on/off control of consumer switches. UI-configured only (config flow); no YAML. Version lives in `custom_components/energy_manager/manifest.json` (`version`). Runtime deps (`pvlib`, `aiohttp`, `pandas`) are declared there, not in a requirements file.

## Commands

```bash
pip install -r requirements-dev.txt
pytest                              # all tests (config in pyproject.toml, -q)
pytest tests/test_consumer_budget.py            # one file
pytest tests/test_policy_arbiter.py -k name     # one test
```

CI (`.github/workflows/tests.yml`) runs pytest on Python 3.12 and 3.13. `.github/workflows/release.yml` publishes a GitHub Release `vX.Y.Z` automatically when a new `manifest.json` version lands on `main`. There is no linter config. `push_to_github.bat` / `pull_from_github.bat` are helper scripts.

## Architecture

- `__init__.py` sets up the config entry, registers services (`reset_consumer_learn`, `clear_integration_alerts`; schemas in `services.yaml`) and forwards to platforms. `sensor.py`/`select.py`/`switch.py` are 5-line shims; the real entities are in `entities/`.
- `coordinator.py` (`EnergyManagerCoordinator`, a `DataUpdateCoordinator`, ~1400 lines) is the hub: each `_async_update_data` reads HA sensor states, refreshes the forecast, builds an `EnergyModel`, runs the `DecisionEngine`, applies a normal↔wasting dwell, then drives the `LoadManager`. Entities just read `coordinator.data`.
- `engine/` is mostly pure logic (`energy_model`, `decision_engine`, `policy/`, `consumer_budget`, `battery_horizon`, `forecast_series`, `house_delta_sample_math`, …), but several modules import `homeassistant` (`load_manager`, `consumer_learn*`, `baseline_profile_*`, `battery_power_*`, `forecast_engine`, `forecast_cache`) and are not loaded by the test conftest:
  - `energy_model.py` – shared derived state (SOC, margins, forecast availability) passed to everything.
  - `decision_engine.py` → `engine/policy/` – `merge_policy` in `arbiter.py` merges manual override, `emergency_advisor`, `forecast_strategy_advisor` (strategy low/medium/high/full; has a no-forecast SOC-band fallback) and `state_mode_advisor` into a `PolicyDecision`. Modes: `saving`, `normal`, `wasting`, `emergency_saving`.
  - `forecast_engine.py` + `forecast_cache.py` – Open-Meteo irradiance → pvlib multi-string PV kW; hourly kW is persisted in HA `.storage` and used to rebuild the forecast when the API is down.
  - `load_manager.py`, `consumer_budget.py`, `consumer_learn*.py` – consumer turn-on/off with delays/priorities, power budgeting, and learned per-consumer power. `baseline_profile_*`, `battery_*_learn`/`*_cache` learn house baseline load and battery power limits.
- `config_flow.py` / `config_schema.py` / `const.py` – options menu (consumers are a separate sub-menu; power sensors must be preserved across option edits). All keys and mode/strategy constants are in `const.py`.
- `integration_log.py` (text log under `<config>/energy_manager_logs/` plus the in-memory alerts ring behind the "last alert" sensor) and `telegram_bridge.py` / `telegram_messages.py` (Telegram alerts in Hebrew + optional command polling).
- `consumer_cycle.py` and `entities/switches.py` – per-consumer cycle switches with stable entity IDs; the AUTO CONTROL switch gates turn-on AND wasting/normal turn-offs (consumer is skipped); safety paths (discharge-ceiling shed, saving/emergency bulk off) may still turn it off.
- UI strings: `translations/` and `strings.json` under the integration folder.

## Testing notes

`tests/conftest.py` loads `const.py` and the `engine` modules directly via `importlib` into a fake `energy_manager` package, so tests run **without Home Assistant installed**. Keep the pure `engine/` modules free of `homeassistant` imports (put testable math there, e.g. `house_delta_sample_math.py`), and if a new engine module is needed by tests, register it in `conftest.py`.

## Repo rules (from `.cursor/rules/`, written in Hebrew, always-apply)

- After every task that changes files, commit and `git push` automatically without asking. Stage only relevant files — never `__pycache__`/`.pyc` (they are tracked and show as modified; leave them out), secrets, or `.env`. No `--force` to main, no `--no-verify`.
- On any version bump in `manifest.json`, commit+push immediately (include any other file that states the version). Preferred message: `chore: bump version to X.Y.Z`; feature/fix commits use `feat:`/`fix:` with the version in parentheses, e.g. `fix: ... (v1.18.1)`.
