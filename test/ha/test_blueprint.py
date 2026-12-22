"""Runs the blueprint inside a real Home Assistant core with a fast-forwarded clock (hours of sun and clouds in seconds).

    python3.14 -m venv .venv && .venv/bin/pip install -r test/ha/requirements.txt
    .venv/bin/pytest -q -p no:cacheprovider --asyncio-mode=auto test/ha
"""
import asyncio
import os
import shutil
from datetime import datetime, timezone

import pytest
from homeassistant.setup import async_setup_component
from homeassistant.util import dt as dt_util
from pytest_homeassistant_custom_component.common import async_fire_time_changed

BLUEPRINTS = os.path.join(os.path.dirname(__file__), "..", "..", "blueprints", "automation")
SUN = "sensor.surplus"


@pytest.fixture
def expected_lingering_timers():
    """The blueprint may still be waiting (confirmation, settle delay) when a test ends."""
    return True


@pytest.fixture
async def ha(hass, tmp_path, freezer):
    freezer.move_to(datetime(2026, 6, 1, 10, 0, 0, tzinfo=timezone.utc))
    await hass.config.async_set_time_zone("UTC")
    shutil.copytree(BLUEPRINTS, tmp_path / "blueprints" / "automation")
    hass.config.config_dir = str(tmp_path)
    assert await async_setup_component(hass, "homeassistant", {})
    assert await async_setup_component(hass, "input_boolean", {"input_boolean": {"a": {}, "b": {}}})
    return hass


async def settle():
    for _ in range(60):
        await asyncio.sleep(0)


async def run(hass, freezer, minutes, value=None, unit="W", step=30, **attrs):
    """Lets `minutes` pass; the surplus sensor reports `value` every step (None: it keeps its last state and reports nothing)."""
    for _ in range(int(minutes * 60 / step)):
        freezer.tick(step)
        if value is not None:
            hass.states.async_set(SUN, str(value), {"device_class": "power", "unit_of_measurement": unit, **attrs})
        async_fire_time_changed(hass, dt_util.utcnow())
        await settle()


async def flux(hass, **inputs):
    inputs = {"surplus_sensor": SUN, "load1": "input_boolean.a", "load1_power": 1000, **inputs}
    assert await async_setup_component(hass, "automation", {"automation": {"id": "x", "alias": "x", "use_blueprint": {"path": "sf_flux/solar_surplus_router.yaml", "input": inputs}}})
    await settle()


def on(hass, x="a"):
    return hass.states.is_state(f"input_boolean.{x}", "on")


async def test_starts_on_surplus_and_stops_on_import(ha, freezer):
    await flux(ha)
    await run(ha, freezer, 10, 1100)
    assert not on(ha)
    await run(ha, freezer, 5, 1200)
    assert on(ha)
    await run(ha, freezer, 30, 0)
    assert on(ha)
    await run(ha, freezer, 5, -300)
    assert not on(ha)


async def test_kilowatts(ha, freezer):
    await flux(ha)
    await run(ha, freezer, 10, 1.1, unit="kW")
    assert not on(ha)
    await run(ha, freezer, 5, 5.2, unit="kW")
    assert on(ha)
    await run(ha, freezer, 15, -0.3, unit="kW")
    assert not on(ha)


@pytest.mark.parametrize("odd", ["nan", "inf", "-inf", "12:30"])
async def test_a_text_is_not_a_measurement(ha, freezer, odd):
    await flux(ha)
    await run(ha, freezer, 30, odd)
    assert not on(ha)


async def test_nan_ends_in_the_fail_safe(ha, freezer):
    await flux(ha)
    await run(ha, freezer, 15, 2000)
    assert on(ha)
    await run(ha, freezer, 14, "nan")
    assert not on(ha)


async def test_short_outage_does_not_stop_the_load(ha, freezer):
    """The sensor is unavailable for 5 minutes: below "considered dead after" (10 min), nothing moves."""
    await flux(ha)
    await run(ha, freezer, 9, 2000)
    assert on(ha)
    await run(ha, freezer, 5, "unavailable")
    assert on(ha)
    await run(ha, freezer, 5, 2000)
    assert on(ha)


@pytest.mark.parametrize("state", ["unavailable", None])
async def test_long_outage_stops_the_load(ha, freezer, state):
    await flux(ha)
    await run(ha, freezer, 9, 2000)
    assert on(ha)
    await run(ha, freezer, 14, state)
    assert not on(ha)


async def test_window_end_leaves_the_load_by_default(ha, freezer):
    await flux(ha, active_until="10:30:00")
    await run(ha, freezer, 31, 2000)
    assert on(ha)
    await run(ha, freezer, 60, -1000)
    assert on(ha)


async def test_window_end_can_stop_the_loads(ha, freezer):
    await flux(ha, active_until="10:30:00", stop_at_end=True, load2="input_boolean.b", load2_power=500)
    await run(ha, freezer, 25, 5000)
    assert on(ha) and on(ha, "b")
    await run(ha, freezer, 20, 0)
    assert not on(ha) and not on(ha, "b")
    await ha.services.async_call("input_boolean", "turn_on", {"entity_id": "input_boolean.a"}, blocking=True)
    await run(ha, freezer, 60, 0)
    assert on(ha), "a load switched on by hand after the end is left alone"


async def test_battery_first(ha, freezer):
    ha.states.async_set("sensor.soc", "60")
    await flux(ha, battery_sensor="sensor.soc", battery_min=80)
    await run(ha, freezer, 20, 5000)
    assert not on(ha)
    ha.states.async_set("sensor.soc", "unavailable")
    await run(ha, freezer, 10, 5000)
    assert not on(ha)
    ha.states.async_set("sensor.soc", "80")
    await run(ha, freezer, 5, 5000)
    assert on(ha)
    ha.states.async_set("sensor.soc", "70")
    await run(ha, freezer, 20, 100)
    assert on(ha), "the battery level only holds starts back"


@pytest.mark.parametrize("good,bad", [(60, 60), (75, 15), (60, 300), (30, 120)])
async def test_a_sensor_that_cuts_out_regularly_does_not_prevent_the_stop(ha, freezer, good, bad):
    """Importing 3 kW with a sensor that disappears again and again: the measures that do arrive all say "stop"."""
    await flux(ha)
    await run(ha, freezer, 15, 1500)
    assert on(ha)
    t = 0
    while on(ha) and t < 1200:
        freezer.tick(15)
        ha.states.async_set(SUN, "-3000" if t % (good + bad) < good else "unavailable", {"unit_of_measurement": "W"})
        t += 15
        async_fire_time_changed(ha, dt_util.utcnow())
        await settle()
    assert not on(ha)


async def test_a_sensor_that_alternates_between_two_silent_states_is_dead(ha, freezer):
    await flux(ha, load2="input_boolean.b", load2_power=300)
    await run(ha, freezer, 25, 2000)
    assert on(ha) and on(ha, "b")
    for i in range(8):
        ha.states.async_set(SUN, "unknown" if i % 2 else "unavailable")
        await run(ha, freezer, 4)
    assert not on(ha) and not on(ha, "b")


async def test_pausing_during_the_confirmation_cancels_the_stop(ha, freezer):
    ha.states.async_set("switch.pause", "on")
    await flux(ha, kill_switch="switch.pause")
    await run(ha, freezer, 15, 1500)
    await run(ha, freezer, 1, -3000)
    ha.states.async_set("switch.pause", "off")
    ha.states.async_set(SUN, "unavailable")
    await run(ha, freezer, 30)
    assert on(ha)


async def test_window_end_stops_a_load_whose_plug_reconnects_at_that_moment(ha, freezer):
    await flux(ha, active_from="08:00:00", active_until="11:00:00", stop_at_end=True)
    await run(ha, freezer, 59, 4000)
    assert on(ha)
    await run(ha, freezer, 1.5, 4000)
    ha.states.async_set("input_boolean.a", "unavailable")
    await run(ha, freezer, 0.5, 4000)
    ha.states.async_set("input_boolean.a", "on")
    await run(ha, freezer, 10, 4000)
    assert not on(ha)


async def test_a_load_switched_off_by_hand_during_the_fail_safe_does_not_save_the_others(ha, freezer):
    await flux(ha, load2="input_boolean.b", load2_power=300, max_age_minutes=5)
    await run(ha, freezer, 25, 2000)
    assert on(ha) and on(ha, "b")
    for i in range(12):
        ha.states.async_set(SUN, "unknown" if i % 2 else "unavailable")
        await run(ha, freezer, 0.5)
        if i == 10:
            await ha.services.async_call("input_boolean", "turn_off", {"entity_id": "input_boolean.b"}, blocking=True)
    for i in range(20):
        ha.states.async_set(SUN, "unknown" if i % 2 else "unavailable")
        await run(ha, freezer, 1)
    assert not on(ha)
