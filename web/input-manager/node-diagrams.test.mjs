import assert from "node:assert/strict";
import fs from "node:fs";
import test from "node:test";

const source = fs.readFileSync(new URL("./app.js", import.meta.url), "utf8");

test("node sketches use fixed branch labels and an X centre", () => {
  assert.match(source, /replace\("branch",""\)/);
  assert.match(source, />X<\/text>/);
  assert.doesNotMatch(source, />N<\/text>/);
});

test("crossover branch positions follow the SES sketch", () => {
  assert.match(source, /marker\(105,45,"branch4"\).*marker\(105,83,"branch1"\).*marker\(255,45,"branch3"\).*marker\(255,83,"branch2"\)/s);
});
