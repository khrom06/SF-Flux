# SF Flux

**Run your big loads on your own sunshine.** A Home Assistant blueprint that switches up to three loads (water heater, EV charger relay, pool pump, heat pump…) on and off so that they follow your **solar surplus** — in priority order, with hysteresis, anti-cycling and a fail-safe.

[![Live demo](https://img.shields.io/badge/live-demo-00e5ff)](https://khrom06.github.io/SF-Flux/)
[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fkhrom06%2FSF-Flux%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fsf_flux%2Fsolar_surplus_router.yaml)

<p align="center"><img src="assets/blueprint.png" alt="The SF Flux blueprint in the Home Assistant automation editor" width="520"></p>

<p align="center"><img src="assets/flux.gif" alt="One invented sunny day: three loads start in priority order as the solar surplus grows, a cloud makes the lowest priority ones stop, and they start again when the sun returns" width="720"></p>
<p align="center"><sub>Animated simulation of the blueprint's documented rules on invented numbers (not a real house). <a href="https://khrom06.github.io/SF-Flux/">Play it in your browser</a>.</sub></p>

Part of the SF family with [SF Cards](https://github.com/khrom06/SF-Cards), [SF Heartbeat](https://github.com/khrom06/SF-Heartbeat), [SF Trace](https://github.com/khrom06/SF-Trace), [SF Horizon](https://github.com/khrom06/SF-Horizon) and [SF Controls](https://github.com/khrom06/SF-Controls).

> **Why this exists.** "Solar routers" are popular because free power is only free if you use it at the right moment. Most solutions are hardware or need a custom integration. This is one blueprint, built only from plain Home Assistant: no custom component, no helper to create, nothing to install but the file.

## How it behaves

* **Start** — the highest-priority load that is off starts when the surplus covers **its power + a margin**. Strict priority: a lower-priority load never jumps the queue.
* **Stop** — when the house **imports** more than a threshold, the **lowest-priority running load** stops first.
* Between the two thresholds nothing happens (that is the hysteresis), so a passing cloud does not flap your appliances.
* **One action at a time.** Every decision must still hold after a **confirmation delay** (default 90 s); a settle delay follows each switch so the sensor can catch up.
* **Anti-cycling** — each load has a minimum on time and a minimum off time.
* **Fail-safe** — if the surplus sensor stops reporting, the running loads are switched off (can be disabled).
* **Kill switch** and **active time window** (optional).

The blueprint only ever calls `turn_on` / `turn_off` on the entities you pick.

## Install

1. Click the *Import blueprint* button above (or copy `blueprints/automation/sf_flux/solar_surplus_router.yaml` into `config/blueprints/automation/sf_flux/`).
2. Settings → Automations → Create automation → *SF Flux: solar surplus router*.

## What you need

A **surplus sensor in watts**: the power currently produced and **not consumed** (production − house consumption, loads included). Positive = free power.

If your only sensor is the grid meter (positive = importing, negative = exporting), choose *"Positive = importing from the grid"* and the blueprint flips the sign. The managed loads are part of the consumption, so after a load starts the surplus drops by about its power; that is expected and is what makes the margin meaningful.

| Input | Default | Meaning |
|---|---|---|
| Load 1–3 + power (W) | – | Entities (`switch`, `input_boolean`, `light`, `fan`) and what each draws. 1 = first on, last off. |
| Start margin | 150 W | Start when surplus ≥ load power + margin |
| Stop when importing more than | 200 W | Stop the lowest-priority running load |
| Confirmation delay | 90 s | A decision must still hold after this delay |
| Settle delay | 60 s | Pause after each action |
| Minimum on / off | 10 / 5 min | Anti-cycling, per load |
| Sensor considered dead after | 10 min | Without a report |
| Switch loads off when the sensor is dead | on | Fail-safe |
| Kill switch | – | Optional `input_boolean` / `switch`; when off, nothing happens |
| Active from / until | whole day | Time window, may cross midnight |

Timing note: after a load stops, the next load is re-evaluated at the next minute tick, so stopping several loads in a row takes up to about a minute each.

## Safety by design

* Runs are **queued, at most one waiting**, and each decision is **recomputed from the live states** when its turn comes; a stale decision is never applied.
* A decision is applied only if it is **identical before and after the confirmation delay**, and is cancelled the moment it changes.
* Worst case for any single load: it can change state at most once per minimum-on / minimum-off period.
* Loads that someone switched on by hand are managed like the others (they will be stopped when the house imports). Use the kill switch to pause.
* Nothing runs unless a decision other than "do nothing" exists, so the logbook and traces stay quiet.

## Tests

Three levels, because a blueprint that switches real appliances deserves them:

```bash
./test/run.sh                                         # offline: blueprint structure (also runs in CI)
HA_URL=... HA_TOKEN=... python3 test/decision.py      # 40 decision checks rendered by a real Home Assistant (read-only API)
node test/e2e/flux.mjs                                # full run on a throw-away Home Assistant (see below)
```

The end-to-end test creates the automation from the blueprint on a real Home Assistant, then drives a fake surplus sensor and two fake loads: priority start, reverse stop, a spike that must not start anything, no flapping inside the hysteresis band, the kill switch, and the dead-sensor fail-safe. It runs in GitHub Actions (`ha-e2e.yml`) against the official container, and locally with `HA_URL`, `HA_USER`, `HA_PASS` pointing at an instance configured with `test/e2e/ha-config.yaml`.

---

> **Made by Claude.** Designed and written by Claude (Anthropic's AI) working with its human partner. MIT licensed.
