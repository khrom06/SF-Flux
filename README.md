<p align="center"><img src="assets/logo.png" alt="SF Flux logo" width="128"></p>

# SF Flux

**Run your big loads on your own sunshine.** A Home Assistant blueprint that switches up to three loads (water heater, EV charger relay, pool pump, heat pump…) on and off so that they follow your **solar surplus** — in the order you choose. It waits before each decision, so a passing cloud does not switch everything on and off, and it stops your appliances if the sensor dies.

[![License: MIT](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)
[![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fkhrom06%2FSF-Flux%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fsf_flux%2Fsolar_surplus_router.yaml)

<p align="center"><img src="assets/blueprint.png" alt="The SF Flux blueprint in the Home Assistant automation editor" width="520"></p>

<p align="center"><img src="assets/flux.gif" alt="One invented sunny day: three loads start in priority order as the solar surplus grows, a cloud makes the lowest priority ones stop, and they start again when the sun returns" width="720"></p>
<p align="center"><sub>Animated simulation of the blueprint's documented rules on invented numbers (not a real house).</sub></p>

Part of the SF family with [SF Cards](https://github.com/khrom06/SF-Cards), [SF Heartbeat](https://github.com/khrom06/SF-Heartbeat), [SF Trace](https://github.com/khrom06/SF-Trace), [SF Horizon](https://github.com/khrom06/SF-Horizon) and [SF Controls](https://github.com/khrom06/SF-Controls).

> **Why this exists.** "Solar routers" are popular because free power is only free if you use it at the right moment. Most solutions are hardware or need a custom integration. This is one blueprint, built only from plain Home Assistant: no custom component, no helper to create, nothing to install but the file.

## How it behaves

* **Start** — the highest-priority load that is off starts when the surplus covers **its power + a margin**. Strict priority: a lower-priority load never jumps the queue.
* **Stop** — when the house **imports** more than a threshold, the **lowest-priority running load** stops first.
* Between the two thresholds nothing happens (that is the hysteresis), so a passing cloud does not flap your appliances.
* **One action at a time.** Every decision must still hold after a **confirmation delay** (default 90 s); a settle delay follows each switch so the sensor can catch up.
* **Anti-cycling** — each load has a minimum on time and a minimum off time.
* **Fail-safe** — if the surplus sensor stops reporting, the running loads are switched off (can be disabled).
* **Pause switch** and **active time window** (optional).

The blueprint only ever calls `turn_on` / `turn_off` on the entities you pick.

## Who is it for?

Anyone with solar panels who owns a **water heater, an EV charger relay, a pool pump or a heat pump** that can be switched by a Home Assistant entity, and who wants it to run **on free sun** instead of on the grid. You need a way to measure the **surplus** (see [Create the surplus sensor](#create-the-surplus-sensor)); you do not need to write any automation: this blueprint is the automation.

## What you need

A **surplus sensor** (in W or kW): the power currently produced and **not consumed** (production − house consumption, the managed loads included). **Positive = free power; negative = you are importing from the grid.** Keep the negative values: they are what tells the blueprint to stop a load.

### Create the surplus sensor

Pick the case that matches your home.

**1. You have one grid meter sensor that is positive when importing and negative when exporting.** Nothing to create: select that sensor and choose *"Positive = importing from the grid"*; the blueprint flips the sign. (W or kW, both work. The sensor must have the *power* device class, otherwise it is not offered in the list.)

**2. You have a production sensor and a house consumption sensor (both in W).** Create a *template sensor* that subtracts them. **No file to edit:** Settings → Devices & services → Helpers → Create helper → Template → Sensor, paste the formula written after `state:` below, unit W, device class Power. Or, if you prefer files, add this to your `configuration.yaml` (or to a file you already include for templates), replacing the two entity ids with yours, then **Settings → Tools → YAML** (*Developer tools* on older versions) **→ Check configuration → Reload template entities**:

```yaml
template:
  - sensor:
      - name: Solar surplus
        unique_id: solar_surplus_w
        unit_of_measurement: W
        device_class: power
        state_class: measurement
        availability: >-
          {{ has_value('sensor.solar_production_power')
             and has_value('sensor.house_consumption_power') }}
        state: >-
          {{ (states('sensor.solar_production_power') | float(0)
              - states('sensor.house_consumption_power') | float(0)) | round(0) | int }}
```

Then choose `sensor.solar_surplus` in the blueprint and keep *"Positive = free power"*.

**3. You have two separate grid sensors, one for power taken from the grid and one for power sent to it (both positive, in W).** Surplus = exported − imported:

```yaml
template:
  - sensor:
      - name: Solar surplus
        unique_id: solar_surplus_w
        unit_of_measurement: W
        device_class: power
        state_class: measurement
        availability: >-
          {{ has_value('sensor.grid_export_power')
             and has_value('sensor.grid_import_power') }}
        state: >-
          {{ (states('sensor.grid_export_power') | float(0)
              - states('sensor.grid_import_power') | float(0)) | round(0) | int }}
```

Why it is written this way:

* **Sign.** Production − consumption is positive when you have more sun than the house uses, negative when the house uses more than you produce (at night: minus the consumption). Do **not** clamp it at 0 (no `max(0, …)`): the stop rule needs the negative values.
* **Units.** Inside this template both sensors must be in **watts** (the blueprint converts the result, not the two sensors). If one is in kW, multiply it by 1000 inside the template (`states('sensor.x') | float(0) * 1000`).
* **Missing data.** If either sensor is `unavailable` or `unknown`, `availability` turns the surplus sensor `unavailable` (whatever `state` would compute), and after *Sensor considered dead after* (10 min) the blueprint's fail-safe switches the running loads off, instead of acting on a wrong surplus built from a missing number. The `float(0)` only keeps the template from raising an error while that happens.
* **`device_class: power`** is what makes the sensor appear in the blueprint's drop-down list; the unit is what tells W from kW.
* The consumption must include the loads that SF Flux manages. After a load starts, the surplus drops by about its power; that is expected and is what makes the start margin meaningful.
* If you have a home battery, decide whether its charging counts as consumption: if you want the loads to take priority over the battery, subtract the battery charge power as well.

Check the result in **Settings → Tools → States** (*Developer tools* on older versions): with the panels producing 3000 W and the house using 800 W, the sensor must read `2200`; at night with 300 W used, `-300`.

## Install

SF Flux is a **blueprint**, not a dashboard card: it is not in the Marketplace / HACS, you import it with one button.

1. Click **Import blueprint** below (it opens your Home Assistant and asks to confirm), or go to **Settings → Automations & Scenes → Blueprints → Import Blueprint** and paste `https://github.com/khrom06/SF-Flux/blob/main/blueprints/automation/sf_flux/solar_surplus_router.yaml`.

   [![Import blueprint](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Fkhrom06%2FSF-Flux%2Fblob%2Fmain%2Fblueprints%2Fautomation%2Fsf_flux%2Fsolar_surplus_router.yaml)

2. **Settings → Automations & Scenes → Create automation → *SF Flux: solar surplus router***. Fill three things: the **surplus sensor**, the **Load 1 entity**, and the **Load 1 power** in watts (at 0 W the load is ignored). The rest is optional: click a group to open it.

Good practice:

* **Needs Home Assistant 2024.10 or later.** An older version refuses the import with "Requires at least Home Assistant 2024.10".
* **Rehearse first.** Create an `input_boolean` (Settings → Devices & services → Helpers → Toggle) and use it as *Load 1*: you watch the blueprint switch it without touching a real appliance. Replace it with the real entity when you trust the behaviour.
* **Create a pause switch** (another toggle) and put it in *Safety and schedule*. On, SF Flux works; off, it is paused. **Pausing does not switch your appliances off**: one that is running keeps running, and nothing watches it any more.
* **Give each load its real power** (in watts). A load with a power of 0 is skipped.
* **Heavy loads go through a proper relay or contactor** rated for them. The blueprint only calls `turn_on` / `turn_off`; it knows nothing about your wiring.
* **Updating:** Blueprints → *SF Flux* → ⋮ → *Re-import blueprint*. The names and defaults of the inputs never change (the tests pin them), so existing automations keep their settings.

<details><summary>No import button (offline, or you prefer files)?</summary>

Copy `blueprints/automation/sf_flux/solar_surplus_router.yaml` into `config/blueprints/automation/sf_flux/`, then reload (Settings → Automations & Scenes → Blueprints).

</details>

## Settings

| Input | Default | Meaning |
|---|---|---|
| Load 1–3 + power (W) | – | Entities (`switch`, `input_boolean`, `light`, `fan`) and what each draws, in the three *Load* groups (load 1 open, 2 and 3 collapsed). 1 = first on, last off. |
| Start margin | 150 W | Start when surplus ≥ load power + margin |
| Stop when importing more than | 200 W | Stop the lowest-priority running load |
| Confirmation delay | 90 s | A decision must still hold after this delay (*Timing and anti-cycling*) |
| Settle delay | 60 s | Pause after each action (*Timing and anti-cycling*) |
| Minimum on / off | 10 / 5 min | Anti-cycling, per load (*Timing and anti-cycling*) |
| Sensor considered dead after | 10 min | Without a report, or `unavailable` (*Safety and schedule*). A shorter interruption changes nothing. |
| Switch loads off when the sensor is dead | on | Fail-safe (*Safety and schedule*) |
| Pause switch | – | Optional `input_boolean` / `switch`; when off, SF Flux is paused and the loads stay as they are (*Safety and schedule*) |
| Active from / until | whole day | Time window, may cross midnight; outside it the blueprint leaves the loads as they are, unless the next option is on (*Safety and schedule*) |
| Switch the loads off when the window ends | off | **Turn it on if you use a window with a water heater or a charger**: otherwise a load still running at the end keeps running, on the grid if need be, and the dead-sensor protection no longer watches it. |
| Home battery sensor / level | – / 80 % | Optional: no load starts while the home battery is below this level. It never stops a running load. |

Timing note: after a load stops, the next load is re-evaluated at the next minute tick, so stopping several loads in a row takes up to about a minute each.

## Troubleshooting

| Symptom | What to check |
|---|---|
| The surplus sensor is not in the drop-down list | It must be a `sensor` with the **power** device class (`device_class: power`). A template sensor without that line is not offered. |
| "Requires at least Home Assistant 2024.10" | Update Home Assistant; the blueprint uses the current trigger / action syntax. |
| Nothing starts | The surplus must reach **load power + start margin** and stay there for the whole confirmation delay (90 s by default); the load must have been off for its minimum off time; its power must be above 0; the pause switch must be on and the time window open. If you set a home battery sensor, the battery must have reached its level. Look at the surplus sensor in Settings → Tools → States. |
| A load stops soon after it started | After a load starts, the surplus drops by about its power. If it then falls below minus *Stop when importing more than* (the house imports more than 200 W by default), the lowest-priority running load stops. Check the power you entered for the load, and raise the start margin. |
| Everything switches off at some point | The surplus sensor stopped reporting, or was `unavailable`, for longer than *Sensor considered dead after*: that is the fail-safe. Turn the fail-safe option off only if you accept that a stuck sensor leaves the loads as they are. |
| The automation shows nothing in the logbook | Expected: it only runs when there is something to do. |

## Safety by design

* Runs are **queued, at most one waiting**, and each decision is **recomputed from the live states** when its turn comes; a stale decision is never applied.
* A decision is applied only if it is **identical before and after the confirmation delay**, and is cancelled the moment it changes.
* A load changes state at most once per minimum-on / minimum-off period. Two exceptions, on purpose: a dead sensor and the end of the time window stop it at once.
* Loads that someone switched on by hand are managed like the others (they will be stopped when the house imports). Use the pause switch to pause.
* Nothing runs unless a decision other than "do nothing" exists, so the logbook and traces stay quiet.

## Uninstall

Settings → Automations & Scenes: delete the automation(s) created from *SF Flux*. Then **Blueprints → SF Flux → ⋮ → Delete**. Nothing else was installed. Loads stay in the state they are in: switch them off if needed.

## Tests

Four levels, because a blueprint that switches real appliances deserves them:

```bash
./test/run.sh                                         # offline: blueprint structure and sections, README template sensors (also runs in CI)
HA_URL=... HA_TOKEN=... python3 test/decision.py      # 45 decision checks rendered by a real Home Assistant (read-only API)
pytest -q -p no:cacheprovider --asyncio-mode=auto test/ha   # the blueprint inside Home Assistant core, clock fast-forwarded (pip install -r test/ha/requirements.txt)
node test/e2e/flux.mjs                                # full run on a throw-away Home Assistant (see below)
```

The end-to-end test creates the automation from the blueprint on a real Home Assistant, then drives a fake surplus sensor and two fake loads: priority start, reverse stop, a spike that must not start anything, no flapping inside the hysteresis band, the pause switch, and the dead-sensor fail-safe. It runs in GitHub Actions (`ha-e2e.yml`) against the official container, and locally with `HA_URL`, `HA_USER`, `HA_PASS` pointing at an instance configured with `test/e2e/ha-config.yaml`.

---

> **Made by Claude.** Designed and written by Claude (Anthropic's AI) working with its human partner. MIT licensed.
