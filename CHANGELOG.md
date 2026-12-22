# Changelog

## [Unreleased]
### What you need to do
Blueprints → *SF Flux* → ⋮ → **Re-import blueprint**. Your automations keep their settings. If you use a time window with a water heater or a charger, look at the new option *Switch the loads off when the time window ends*.

### Fixed
- **A surplus sensor in kW did nothing** (5.2 kW was read as 5.2 W). kW and MW are converted.
- **A short interruption of the sensor stopped the loads after 90 s**, whatever *Sensor considered dead after* said. The delay (10 min by default) now applies to an `unavailable` sensor too.
- A state that is not a number (`nan`, `inf`, a text) could start a load, or keep one running. It now counts as "no measurement".

### Added
- **Switch the loads off when the time window ends** (off by default). Until now a load still running at the end of the window ran until someone stopped it.
- **Home battery first** (optional): no load starts while the battery is below the level you choose.
- The optional "kill switch" is now called **pause switch**, because that is what it does: it does not switch the loads off. Same setting, same behaviour.
- README: what you need comes before the installation; uninstall; `SECURITY.md`; GitHub Actions pinned and kept up to date by Dependabot.
- `test/ha`: the blueprint runs inside Home Assistant core with a fast-forwarded clock.

### Changed
- Blueprint editor: the 19 flat inputs are regrouped. The surplus sensor, its sign, the start margin and the stop threshold stay on top; loads 1, 2 and 3 (entity + power each) are sections with an icon and a short description: **load 1 is open**, loads 2 and 3 are collapsed; "Timing and anti-cycling" and "Safety and schedule" are two more collapsed sections. Sections need Home Assistant 2024.6 and the blueprint already requires 2024.10, so `min_version` is unchanged.
- **The existing input keys and their defaults are unchanged**, so automations created from 1.0.0 keep their settings. Only the three "Load n" input labels became "Load n entity" because the section now carries the title.
- README: the dead "Live demo" badge and link are removed (the GitHub Pages site answers 404). The README surplus templates end with `| round(0) | int` so the state is a whole number whatever the `round` filter returns.
- README: who it is for, how to import the blueprint and good practice (rehearse with a toggle helper, kill switch, relay rating, re-import to update), how to build the surplus sensor in watts with a template sensor (production - consumption, or export - import), what the sign and the negative values mean, and a short troubleshooting table.

### Added
- `test/check_blueprints.py` understands input sections (flattening as Home Assistant does, unique keys, valid section keys, `collapsed`, a default for every input hidden in a collapsed section, minimum version) and pins the 19 input keys, their defaults and the open / collapsed state of the sections (load 1 must stay open); `visible:` is rejected until its minimum Home Assistant version is verified.
- `test/check_readme_template.py`: renders the template sensors given in the README (sunny, cloudy, night, decimals, missing sources) and checks the power device class / W unit that the blueprint's sensor list requires.

## [1.0.0] — 2026-11-04
### Added
- Blueprint *SF Flux: solar surplus router*: up to three loads, strict priority, hysteresis, double-checked decisions, anti-cycling, fail-safe, kill switch, time window.
- Decision tests on a real Home Assistant (read-only) and an end-to-end test on a throw-away instance.
