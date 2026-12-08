import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";

const app=fs.readFileSync(new URL("./app.js",import.meta.url),"utf8");
const css=fs.readFileSync(new URL("./fan-editor.css",import.meta.url),"utf8");

test("fan editor separates exhaust and supply curves",()=>{assert.match(app,/Exhaust Curve/);assert.match(app,/Supply Curve/);assert.match(app,/Outflow/);assert.match(app,/Inflow/);});
test("fan editor plots pressure against flow with both series",()=>{assert.match(app,/Pressure versus flow fan curve/);assert.match(app,/polyline class="curve exhaust"/);assert.match(app,/polyline class="curve supply"/);assert.match(css,/fan-chart/);});
test("impulse editor matches the SES 4.1 interface",()=>{for(const label of ["Flow Rate","Pressure Efficiency","Discharge Velocity","Switch On Time","Switch Off Time"])assert.match(app,new RegExp(label));assert.doesNotMatch(app,/Air curtains/);assert.doesNotMatch(app,/data-impulse-field="thrust"/);});
