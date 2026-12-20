#!/usr/bin/env python3
"""Checks the `template:` sensors given in the README (how to build the surplus sensor): the YAML is valid, they carry what the blueprint's
drop-down needs (power device class, unit W), and their `state` / `availability` templates give the right numbers, including negative values,
decimals and missing data.

The templates are rendered with plain Jinja2 plus small stand-ins for `states()` / `has_value()` and Home Assistant's `float` / `round`
filters (`float` without a default raises on invalid input, `round` is emulated as returning a float (the README adds `| int`)). It is a
check of the arithmetic and of the guards, not of Home Assistant itself. Needs PyYAML and Jinja2.
"""
import os
import re
import sys

import jinja2
import yaml

ROOT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
readme = open(os.path.join(ROOT, "README.md"), encoding="utf-8").read()
blocks = [b for b in re.findall(r"```yaml\n(.*?)```", readme, re.S) if b.lstrip().startswith("template:")]
problems = []

_NO_DEFAULT = object()
UNAVAILABLE = ("unavailable", "unknown", "none", "")


def ha_float(value, default=_NO_DEFAULT):
    try:
        return float(value)
    except (ValueError, TypeError):
        if default is _NO_DEFAULT:
            raise ValueError(f"float got invalid input '{value}'")
        return default


def ha_round(value, precision=0, method="common", default=_NO_DEFAULT):
    # Deliberately conservative: a float even at precision 0 (what plain Jinja does), so the README must not depend on it returning an int.
    return round(float(value), precision)


def render(tpl, states):
    env = jinja2.Environment()
    env.filters["float"] = ha_float
    env.filters["round"] = ha_round
    env.globals["states"] = lambda e: states.get(e, "unknown")
    env.globals["has_value"] = lambda e: states.get(e, "unknown") not in UNAVAILABLE
    return env.from_string(tpl).render().strip()


if len(blocks) < 2:
    problems.append(f"README: expected at least 2 template sensor examples, found {len(blocks)}")

# (production or export, consumption or import) -> expected state, per example (matched on the entity ids the example uses)
CASES = [
    (("3000", "800"), "2200", "sunny: 3000 W produced, 800 W used"),
    (("500", "1200"), "-700", "cloudy: the house imports 700 W -> negative, never clamped to 0"),
    (("0", "300"), "-300", "night"),
    (("1234.6", "200.4"), "1034", "decimals are rounded to whole watts"),
    (("0", "0"), "0", "zero"),
]
for n, block in enumerate(blocks, 1):
    try:
        doc = yaml.safe_load(block)
        sensor = doc["template"][0]["sensor"][0]
    except Exception as e:  # noqa: BLE001 - any parse problem is a failure of the README
        problems.append(f"example {n}: cannot read the template sensor: {e}")
        continue
    if sensor.get("device_class") != "power" or sensor.get("unit_of_measurement") != "W":
        problems.append(f"example {n}: needs device_class: power and unit_of_measurement: W (otherwise the blueprint's sensor list does not offer it)")
    if sensor.get("state_class") != "measurement":
        problems.append(f"example {n}: state_class should be measurement")
    if not sensor.get("unique_id"):
        problems.append(f"example {n}: unique_id is missing (the sensor could not be renamed or customised in the UI)")
    ids = sorted(set(re.findall(r"states\('([\w.]+)'\)", sensor["state"])))
    avail_ids = sorted(set(re.findall(r"has_value\('([\w.]+)'\)", sensor["availability"])))
    if len(ids) != 2 or ids != avail_ids:
        problems.append(f"example {n}: state uses {ids} but availability checks {avail_ids}")
        continue
    # the first entity of the subtraction is the minuend: find it in the template text
    first = re.search(r"states\('([\w.]+)'\)", sensor["state"]).group(1)
    if not re.search(r"production|export", first):   # surplus = what is produced / exported MINUS what is consumed / imported, never the reverse
        problems.append(f"example {n}: the first term of the subtraction must be the production / export sensor, found {first}")
    second = [i for i in ids if i != first][0]
    for (a, b), want, label in CASES:
        st = {first: a, second: b}
        try:
            got = render(sensor["state"], st)
        except Exception as e:  # noqa: BLE001
            got = f"error: {e}"
        if got != want:
            problems.append(f"example {n}, {label}: state {got!r}, expected {want!r}")
        if render(sensor["availability"], st) != "True":
            problems.append(f"example {n}, {label}: should be available")
    for bad in UNAVAILABLE[:3]:
        for who in (first, second):
            st = {first: "1000", second: "500", who: bad}
            if render(sensor["availability"], st) != "False":
                problems.append(f"example {n}: {who} = {bad!r} must make the surplus sensor unavailable")
            try:
                render(sensor["state"], st)
            except Exception as e:  # noqa: BLE001
                problems.append(f"example {n}: the state template must not raise while a source is {bad!r} ({e})")
    print(f"checked README example {n}: {first} - {second}")

if problems:
    print("\n".join("FAIL " + p for p in problems))
    sys.exit(1)
print(f"OK: {len(blocks)} README template sensors render the expected surplus")
