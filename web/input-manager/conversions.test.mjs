import assert from "node:assert/strict";
import test from "node:test";
import fs from "node:fs";
import vm from "node:vm";
const context = {};
vm.runInNewContext(fs.readFileSync(new URL("./conversions.js", import.meta.url), "utf8"), context);
const { convert, units } = context.SESConversions;

test("temperature conversion matches freezing point", () => {
  assert.equal(convert(0, "temperature", "SI", "IP"), 32);
  assert.equal(convert(32, "temperature", "IP", "SI"), 0);
});

test("temperature differences convert without an offset", () => {
  assert.equal(convert(18, "temperatureDelta", "IP", "SI"), 10);
  assert.equal(convert(10, "temperatureDelta", "SI", "IP"), 18);
});

test("pressure conversion round-trips without display drift", () => {
  const source = 101.325;
  assert.ok(Math.abs(convert(source, "pressure", "SI", "IP") - 29.9213) < 0.001);
  const inchesHg = units.pressure.IP.fromCanonical(source);
  const roundTrip = units.pressure.IP.toCanonical(inchesHg);
  assert.ok(Math.abs(roundTrip - source) < 1e-10);
});

test("length and airflow use exact conversion constants", () => {
  assert.ok(Math.abs(convert(1, "length", "SI", "IP") - 3.280839895) < 1e-9);
  assert.ok(Math.abs(convert(1, "airflow", "SI", "IP") - 35.31466672) < 1e-8);
});

test("section initial airflow converts between cubic metres per second and CFM", () => {
  assert.ok(Math.abs(convert(1, "airflowCfm", "SI", "IP") - 2118.880003) < 0.00001);
  assert.ok(Math.abs(convert(2118.880003, "airflowCfm", "IP", "SI") - 1) < 0.00001);
});

test("all form quantities round-trip", () => {
  for (const quantity of ["speed", "velocity", "power", "force", "mass", "density", "fanPressure", "time", "percent"]) {
    const ip = convert(12.345, quantity, "SI", "IP");
    assert.ok(Math.abs(convert(ip, quantity, "IP", "SI") - 12.345) < 1e-9, quantity);
  }
});
