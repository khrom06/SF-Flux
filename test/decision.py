#!/usr/bin/env python3
"""Tests the decision logic of the SF Flux blueprint with Home Assistant's own template engine.

POST /api/template is read-only: nothing is created, changed or triggered on the instance.
The blueprint's decision template has two parts: A gathers facts from Home Assistant (sensor value, freshness, load states, window), B is a pure
decision over those facts. B is tested with made-up facts (table below); A is tested against real entities of the instance.
Usage:  HA_URL=http://homeassistant.local:8123 HA_TOKEN=<long-lived token> python3 test/decision.py
Without HA_URL / HA_TOKEN the test is skipped (exit 0). Needs PyYAML.
"""
import json
import os
import sys
import urllib.request

import yaml

if not os.environ.get("HA_URL") or not os.environ.get("HA_TOKEN"):
    print("SKIP: set HA_URL and HA_TOKEN to run the decision tests against a live Home Assistant")
    sys.exit(0)

BASE = os.environ["HA_URL"].rstrip("/")
HEAD = {"Authorization": "Bearer " + os.environ["HA_TOKEN"], "User-Agent": "curl/8", "Content-Type": "application/json"}
BP = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "blueprints", "automation", "sf_flux", "solar_surplus_router.yaml")


class Loader(yaml.SafeLoader):
    """SafeLoader plus the `!input` tag Home Assistant blueprints use (no arbitrary object construction)."""


Loader.add_constructor("!input", lambda loader, node: {"__input__": loader.construct_scalar(node)})


def req(path, body=None):
    r = urllib.request.Request(BASE + path, data=json.dumps(body).encode() if body else None, headers=HEAD)
    return urllib.request.urlopen(r, timeout=30).read().decode().strip()


def render(tpl):
    return req("/api/template", {"template": tpl})


bp = yaml.load(open(BP), Loader)
wrapped = bp["conditions"][0]["value_template"]
decision = wrapped.split("{% set decision %}", 1)[1].split("{% endset %}", 1)[0]
cut = decision.index("{% set d = namespace")
part_a, part_b = decision[:cut], decision[cut:]
failures = 0


def expect(name, got, want):
    global failures
    ok = got == want
    failures += 0 if ok else 1
    print(("OK   " if ok else "FAIL ") + name + ("" if ok else f" (got {got!r}, want {want!r})"))


def load(entity, power, on=False, age=60, usable=True):
    return {"entity": entity, "power": power, "on": on, "usable": usable, "age": age}


def decide(sur, loads, fresh=True, enabled=True, in_window=True, fail_safe=True, stop=200, margin=150, min_on=10, min_off=5, dead=None, battery_ok=True, stop_at_end=False, since_end=0):
    facts = ("{% set sur = " + json.dumps(sur) + " %}{% set fresh = " + json.dumps(fresh) + " %}{% set loads = " + json.dumps(loads) + " %}"
             "{% set enabled = " + json.dumps(enabled) + " %}{% set in_window = " + json.dumps(in_window) + " %}{% set fail_safe = " + json.dumps(fail_safe) + " %}"
             "{% set stop_import = " + str(stop) + " %}{% set start_margin = " + str(margin) + " %}{% set min_on = " + str(min_on) + " %}{% set min_off = " + str(min_off) + " %}")
    dead = (not fresh) if dead is None else dead
    facts += "".join("{% set " + k + " = " + json.dumps(v) + " %}" for k, v in (("dead", dead), ("battery_ok", battery_ok), ("stop_at_end", stop_at_end), ("since_end", since_end)))
    return render(facts + part_b).strip()


A, B, C = load("switch.a", 1000), load("switch.b", 2000), load("switch.c", 500)
on = lambda l, age=60: {**l, "on": True, "age": age}

# ---- starting ----
expect("surplus covers load 1 + margin -> start it", decide(1150, [A, B, C]), "on:switch.a")
expect("one watt short -> nothing", decide(1149, [A, B, C]), "none")
expect("priority: load 1 first even if load 2 would also fit", decide(5000, [A, B, C]), "on:switch.a")
expect("load 1 on, plenty of surplus -> load 2", decide(2200, [on(A), B, C]), "on:switch.b")
expect("strict priority: load 2 not started while load 1 waits for more surplus", decide(1000, [A, B, C]), "none")
expect("strict priority: a small lower load does not jump the queue", decide(700, [load("switch.big", 3000), C]), "none")
expect("everything already on -> nothing", decide(9000, [on(A), on(B), on(C)]), "none")
expect("unusable (unavailable) load is skipped", decide(2500, [load("switch.a", 1000, usable=False), B]), "on:switch.b")
expect("load with 0 W configured is never started", decide(9000, [load("switch.a", 0)]), "none")
expect("minimum off time not elapsed -> wait", decide(5000, [load("switch.a", 1000, age=4)]), "none")
expect("minimum off time exactly elapsed -> start", decide(5000, [load("switch.a", 1000, age=5)]), "on:switch.a")
# ---- stopping ----
expect("importing more than the threshold -> stop the lowest priority running load", decide(-250, [on(A), on(B), on(C)]), "off:switch.c")
expect("lowest running load (not the last configured) is chosen", decide(-250, [on(A), on(B), C]), "off:switch.b")
expect("minimum on time not elapsed -> wait (never stop a higher priority load instead)", decide(-250, [on(A), on(B, age=3)]), "none")
expect("minimum on time exactly elapsed -> stop", decide(-250, [on(A, age=10)]), "off:switch.a")
expect("importing exactly at the threshold -> stop", decide(-200, [on(A)]), "off:switch.a")
expect("importing less than the threshold -> keep running", decide(-199, [on(A)]), "none")
expect("hysteresis: small positive surplus never stops a load", decide(50, [on(A)]), "none")
expect("importing but nothing is running -> nothing", decide(-500, [A, B]), "none")
# ---- guards ----
expect("kill switch off -> nothing, even with a huge surplus", decide(9000, [A], enabled=False), "none")
expect("outside the active window -> nothing", decide(9000, [A], in_window=False), "none")
expect("dead sensor + fail-safe -> stop the lowest priority running load", decide(0, [on(A), on(B)], fresh=False), "off:switch.b")
expect("dead sensor + fail-safe ignores the minimum on time", decide(0, [on(A, age=1)], fresh=False), "off:switch.a")
expect("dead sensor + fail-safe off -> nothing", decide(0, [on(A)], fresh=False, fail_safe=False), "none")
expect("dead sensor never starts a load", decide(9000, [A], fresh=False), "none")
expect("no loads configured -> nothing", decide(9000, []), "none")
expect("kill switch also disables the fail-safe", decide(0, [on(A)], fresh=False, enabled=False), "none")

expect("silent sensor, not dead yet -> nothing", decide(0, [on(A)], fresh=False, dead=False), "none")
expect("home battery too low -> no start", decide(9000, [A], battery_ok=False), "none")
expect("home battery too low never stops a load", decide(100, [on(A)], battery_ok=False), "none")
expect("window ended, option on -> stop a load that was running", decide(0, [on(A, age=60)], in_window=False, stop_at_end=True, since_end=5), "off:switch.a")
expect("window ended, option on -> a load switched on since then is left alone", decide(0, [on(A, age=3)], in_window=False, stop_at_end=True, since_end=5), "none")

# ---- part A against the real instance ----
states = {s["entity_id"]: s for s in json.loads(req("/api/states"))}
sensor = next(i for i, s in states.items() if i.startswith("sensor.") and s["attributes"].get("device_class") == "power" and s["state"] not in ("unavailable", "unknown"))
switch = next(i for i, s in states.items() if i.startswith("switch.") and s["state"] in ("on", "off"))
base = ("{% set surplus_sensor = '" + sensor + "' %}{% set invert = false %}{% set max_age = 100000 %}{% set load1 = '" + switch + "' %}{% set load1_power = 500 %}{% set load2 = '' %}{% set load2_power = 0 %}"
        "{% set load3 = 'switch.sf_flux_does_not_exist' %}{% set load3_power = 100 %}{% set kill_switch = '' %}{% set battery_sensor = '' %}{% set battery_min = 80 %}{% set t_from = '00:00:00' %}{% set t_to = '23:59:59' %}")
real = float(states[sensor]["state"]) * {"kW": 1000, "MW": 1000000}.get(states[sensor]["attributes"].get("unit_of_measurement"), 1)
expect("A: sensor value read", float(render(base + part_a + "{{ sur }}")), real)
expect("A: sign inverted for grid-positive meters", float(render(base.replace("invert = false", "invert = true") + part_a + "{{ sur }}")), -real)
expect("A: fresh when it reported recently", render(base + part_a + "{{ fresh }}"), "True")
expect("A: stale when the report is older than the limit", render(base.replace("max_age = 100000", "max_age = 0.00001") + part_a + "{{ fresh }}"), "False")
expect("A: only configured loads are listed (empty slot skipped), missing entity unusable", render(base + part_a + "{{ loads | map(attribute='usable') | list }}"), "[True, False]")
expect("A: load state read", render(base + part_a + "{{ loads[0].on }}"), str(states[switch]["state"] == "on"))
expect("A: window covering the whole day", render(base + part_a + "{{ in_window }}"), "True")
future = base.replace("{% set t_from = '00:00:00' %}{% set t_to = '23:59:59' %}", "")
expect("A: window in the future -> closed", render(future + "{% set t_from = (now() + timedelta(hours=1)).strftime('%H:%M:%S') %}{% set t_to = (now() + timedelta(hours=2)).strftime('%H:%M:%S') %}" + part_a + "{{ in_window }}"), "False")
tnow = render("{{ now().strftime('%H:%M:%S') }}")
def window(t_from, t_to):
    return render(future + "{% set t_from = '" + t_from + "' %}{% set t_to = '" + t_to + "' %}" + part_a + "{{ in_window }}")
expect("A: window crossing midnight (22:00-06:00) agrees with the clock", window("22:00:00", "06:00:00"), str(tnow >= "22:00:00" or tnow <= "06:00:00"))
expect("A: daytime window (08:00-18:00) agrees with the clock", window("08:00:00", "18:00:00"), str("08:00:00" <= tnow <= "18:00:00"))
expect("A: window that excludes now by construction -> closed", render(future + "{% set t_from = (now() + timedelta(hours=1)).strftime('%H:%M:%S') %}{% set t_to = (now() - timedelta(hours=1)).strftime('%H:%M:%S') %}" + part_a + "{{ in_window }}"), "False")
expect("A: missing sensor -> not fresh, no crash", render(base.replace(sensor, "sensor.sf_flux_missing") + part_a + "{{ fresh }}"), "False")
knobs = "{% set stop_at_end = false %}{% set fail_safe = true %}{% set stop_import = 200 %}{% set start_margin = 150 %}{% set min_on = 10 %}{% set min_off = 5 %}"
full = render(base + knobs + part_a + part_b).strip()
check_full = full in ("none",) or full.startswith(("on:", "off:"))
expect("whole decision template renders to a valid verdict on real entities", check_full, True)
print("FAILED: %d" % failures if failures else "All decision checks passed")
sys.exit(1 if failures else 0)
