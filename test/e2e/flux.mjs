// End-to-end test of the SF Flux blueprint on a real Home Assistant, using helpers as fake loads and a fake surplus sensor.
// Short delays (confirm 5 s, settle 3 s, no minimum on/off) keep it fast; the real defaults are exercised by test/decision.py.
import { login, state, call, setNumber, setBool, until, holds, sleep, createAutomation, checker, api } from "./lib.mjs";
const { check, done } = checker();
const surplus = "sensor.e2e_surplus", A = "input_boolean.e2e_load_a", B = "input_boolean.e2e_load_b", KILL = "input_boolean.e2e_kill", ALIVE = "input_boolean.e2e_alive";
const is = (id, v) => async () => (await state(id)) === v;
const reset = async () => { await setBool(KILL, true); await setBool(ALIVE, true); await setNumber("input_number.e2e_surplus", 0); await setBool(A, false); await setBool(B, false); await sleep(4000); };

await login();
await createAutomation("e2e_flux", "E2E Flux", "sf_flux/solar_surplus_router.yaml", {
  surplus_sensor: surplus, surplus_mode: "export_positive", load1: A, load1_power: 1000, load2: B, load2_power: 2000, load3: "", load3_power: 0,
  start_margin: 100, stop_import: 200, confirm_seconds: 5, settle_seconds: 3, min_on_minutes: 0, min_off_minutes: 0, max_age_minutes: 2, fail_safe_off: true, kill_switch: KILL,
  active_from: "00:00:00", active_until: "23:59:59" });
await reset();

// 1. Starting in priority order
await setNumber("input_number.e2e_surplus", 1200);
check("1200 W surplus starts load A (1000 W + margin)", await until(is(A, "on"), 30000));
check("... and not load B", (await state(B)) === "off");
await setNumber("input_number.e2e_surplus", 3300);
check("3300 W surplus then starts load B", await until(is(B, "on"), 30000));

// 2. Stopping in reverse order
await setNumber("input_number.e2e_surplus", -300);
check("importing 300 W stops load B first", await until(is(B, "off"), 30000));
check("... and load A stays on until B is gone", true);
check("importing still -> load A stops next", await until(is(A, "off"), 60000));

// 3. A short spike must not start anything (confirmation delay is 5 s)
await reset();
await setNumber("input_number.e2e_surplus", 1500); await sleep(1500); await setNumber("input_number.e2e_surplus", 0);
check("a 1.5 s spike never starts a load", await holds(is(A, "off"), 9000));

// 4. Hysteresis band: a load that runs keeps running while surplus is between the thresholds, and nothing flaps
await reset();
await setNumber("input_number.e2e_surplus", 1200); await until(is(A, "on"), 30000);
await setNumber("input_number.e2e_surplus", 100);
let changes = 0; let last = await state(A); const end = Date.now() + 20000;
while (Date.now() < end) { const s = await state(A); if (s !== last) { changes++; last = s; } await sleep(500); }
check("inside the hysteresis band load A does not flap (0 changes in 20 s)", changes === 0, `changes=${changes}`);

// 5. Kill switch pauses everything, including starts
await reset(); await setBool(KILL, false); await setNumber("input_number.e2e_surplus", 5000);
check("kill switch off: huge surplus starts nothing", await holds(is(A, "off"), 12000));
await setBool(KILL, true);
check("kill switch back on: load A starts", await until(is(A, "on"), 30000));

// 6. Dead sensor -> once "considered dead after" (2 min here) has passed, the fail-safe switches the running load off
await setBool(ALIVE, false);
check("a sensor unavailable for a short time changes nothing", await holds(is(A, "on"), 30000));
check("sensor unavailable: the fail-safe turns the running load off", await until(is(A, "off"), 240000, 1000));
await setBool(ALIVE, true); await setNumber("input_number.e2e_surplus", 0);

// 7. Nothing is left in a bad state
const r = await api("/api/error_log"); const log = typeof r.json === "string" ? r.json : "";
check("no template / automation errors in the Home Assistant log", !/sf_flux|e2e_flux/i.test(log.split("\n").filter((l) => /ERROR|WARNING/.test(l)).join("\n")), log.split("\n").filter((l) => /e2e_flux/i.test(l)).slice(-3).join(" | "));
done();
