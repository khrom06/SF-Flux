#!/usr/bin/env python3
"""Offline sanity checks for every blueprint in this repository (no Home Assistant needed).

Checks: valid YAML, the blueprint header is complete, every `!input name` refers to a declared input, every declared input is used,
every input has a name, and selector/default shapes are plausible. Inputs may be grouped in sections (`name`, `icon`, `description`,
`collapsed`, `input`; Home Assistant 2024.6+): the inputs are flattened like Home Assistant does, a key may only appear once, and a blueprint that
uses sections must require at least 2024.6. `visible:` is not used (its minimum Home Assistant version has not been verified). The flat input keys
and their defaults are pinned (EXPECTED_DEFAULTS): existing automations keep working only if they do not change. Needs PyYAML.
"""
import glob
import os
import sys

import yaml

used = set()

SECTION_KEYS = {"name", "icon", "description", "collapsed", "input"}
# Flat input keys of solar_surplus_router.yaml and their defaults. Existing automations store their values under these keys, so renaming or
# removing one, or changing a default, silently changes what they do. `None` = no default (required).
EXPECTED_DEFAULTS = {
    "solar_surplus_router.yaml": {
        "surplus_sensor": None, "surplus_mode": "export_positive", "load1": "", "load1_power": 0, "load2": "", "load2_power": 0, "load3": "", "load3_power": 0,
        "start_margin": 150, "stop_import": 200, "confirm_seconds": 90, "settle_seconds": 60, "min_on_minutes": 10, "min_off_minutes": 5,
        "max_age_minutes": 10, "fail_safe_off": True, "kill_switch": "", "active_from": "00:00:00", "active_until": "23:59:59",
        "stop_at_end": False, "battery_sensor": "", "battery_min": 80},
}
# Sections that must stay collapsed so the editor opens on the few essential inputs, and the ones that must stay OPEN: load 1 holds the only
# mandatory setting (a collapsed load 1 would give an automation without any load, which never acts and raises no error).
EXPECTED_COLLAPSED = {"solar_surplus_router.yaml": {"load_2", "load_3", "timing", "safety"}}
EXPECTED_OPEN = {"solar_surplus_router.yaml": {"load_1"}}


def flatten(raw, problems, rel):
    """Mirror Home Assistant's Blueprint.inputs: a section is any entry that has an `input` key; its inputs join the flat list."""
    flat = {}
    for key, value in raw.items():
        if isinstance(value, dict) and "input" in value:
            extra = set(value) - SECTION_KEYS
            if extra:
                problems.append(f"{rel}: section '{key}' has unknown key(s) {sorted(extra)}")
            if "collapsed" in value and not isinstance(value["collapsed"], bool):
                problems.append(f"{rel}: section '{key}': collapsed must be true or false")
            if not value.get("name"):
                problems.append(f"{rel}: section '{key}' has no name")
            if not isinstance(value["input"], dict) or not value["input"]:
                problems.append(f"{rel}: section '{key}' is empty")
                continue
            if any(isinstance(v, dict) and "input" in v for v in value["input"].values()):
                problems.append(f"{rel}: section '{key}' contains a section (sections cannot be nested)")
            for name, spec in value["input"].items():
                if value.get("collapsed") is True and not (isinstance(spec, dict) and "default" in spec):
                    problems.append(f"{rel}: input '{name}' is in the collapsed section '{key}' but has no default (Home Assistant needs one to hide it)")
                if name in flat:
                    problems.append(f"{rel}: input key '{name}' is used twice")
                flat[name] = spec
        else:
            if key in flat:
                problems.append(f"{rel}: input key '{key}' is used twice")
            flat[key] = value
    return flat


class Loader(yaml.SafeLoader):
    """SafeLoader plus the `!input` tag used by Home Assistant blueprints (records the names it sees)."""


def _input(loader, node):
    used.add(loader.construct_scalar(node))
    return {"__input__": loader.construct_scalar(node)}


Loader.add_constructor("!input", _input)
root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
files = sorted(glob.glob(os.path.join(root, "blueprints", "**", "*.yaml"), recursive=True))
problems = []
if not files:
    problems.append("no blueprint found")
for f in files:
    used.clear()
    rel = os.path.relpath(f, root)
    try:
        doc = yaml.load(open(f), Loader)
    except yaml.YAMLError as e:
        problems.append(f"{rel}: invalid YAML: {e}")
        continue
    bp = doc.get("blueprint") or {}
    for key in ("name", "description", "domain", "author", "input"):
        if not bp.get(key):
            problems.append(f"{rel}: blueprint.{key} is missing")
    raw_inputs = bp.get("input") or {}
    declared = flatten(raw_inputs, problems, rel)
    sections = {k: v for k, v in raw_inputs.items() if isinstance(v, dict) and "input" in v}
    min_version = str(((bp.get("homeassistant") or {}).get("min_version")) or "0")
    if sections and tuple(int(x) for x in min_version.split(".")[:2]) < (2024, 6):
        problems.append(f"{rel}: sections need homeassistant.min_version >= 2024.6 (found {min_version})")
    if "visible" in str(doc.get("blueprint")):
        problems.append(f"{rel}: 'visible' is used; its minimum Home Assistant version has not been verified for this repository")
    base = os.path.basename(f)
    if base in EXPECTED_DEFAULTS:
        exp = EXPECTED_DEFAULTS[base]
        for name in sorted(set(exp) - set(declared)):
            problems.append(f"{rel}: input '{name}' disappeared (existing automations use it)")
        for name in sorted(set(declared) - set(exp)):
            problems.append(f"{rel}: new input '{name}': add it to EXPECTED_DEFAULTS (and give it a default so existing automations keep working)")
        for name, want in exp.items():
            spec = declared.get(name) or {}
            if name in declared and spec.get("default", None) != want:
                problems.append(f"{rel}: default of '{name}' changed: {spec.get('default', None)!r} (expected {want!r})")
        for name in sorted(EXPECTED_COLLAPSED.get(base, set())):
            if not (sections.get(name) or {}).get("collapsed") is True:
                problems.append(f"{rel}: section '{name}' must exist with collapsed: true")
        for name in sorted(EXPECTED_OPEN.get(base, set())):
            if name not in sections or sections[name].get("collapsed") is True:
                problems.append(f"{rel}: section '{name}' must exist and stay open (collapsed: false)")
    for name, spec in declared.items():
        if not isinstance(spec, dict) or not spec.get("name"):
            problems.append(f"{rel}: input '{name}' has no name")
        if isinstance(spec, dict) and "selector" not in spec:
            problems.append(f"{rel}: input '{name}' has no selector")
    for name in sorted(used - set(declared)):
        problems.append(f"{rel}: '!input {name}' is not a declared input")
    for name in sorted(set(declared) - used):
        problems.append(f"{rel}: input '{name}' is declared but never used")
    for key in ("triggers", "actions"):
        if key not in doc:
            problems.append(f"{rel}: top-level '{key}' is missing")
    print(f"checked {rel}: {len(declared)} inputs ({len(sections)} sections), {len(used)} used")
if problems:
    print("\n".join("FAIL " + p for p in problems))
    sys.exit(1)
print("OK: all blueprints pass the offline checks")
