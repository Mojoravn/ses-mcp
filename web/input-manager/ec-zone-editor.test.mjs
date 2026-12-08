import test from "node:test";
import assert from "node:assert/strict";
import fs from "node:fs";

const app=fs.readFileSync(new URL("./app.js",import.meta.url),"utf8");
const catalog=fs.readFileSync(new URL("./form-catalog.js",import.meta.url),"utf8");

test("EC-zone editor uses the three SES 4.1 zone types",()=>{
  for(const label of ["1 - Controlled","2 - Uncontrolled","3 - Non-Inertial Vent Shaft"]){
    assert.match(catalog,new RegExp(label));
    assert.match(app,new RegExp(label));
  }
});

test("EC-zone editor mirrors the old pick-list workflow",()=>{
  assert.match(app,/Pick From…/);
  assert.match(app,/Zone Segments/);
  assert.match(app,/data-assign-sections/);
  assert.match(app,/data-remove-sections/);
  assert.match(app,/zoneType===1\?lines:zoneType===3\?vents/);
});

test("design temperatures are shown only for controlled zones",()=>{
  assert.match(app,/zoneType===1\?`<section class="zone-temperatures"/);
  assert.match(app,/Morning Rush Hour/);
  assert.match(app,/Evening Rush Hour/);
});
