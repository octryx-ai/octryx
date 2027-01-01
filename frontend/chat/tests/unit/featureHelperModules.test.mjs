// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/featureHelperModules.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { validityError } from "../../src/features/devices/loginValidity.ts";
import { externalOnlyGroups } from "../../src/features/navigation/externalNavGroups.ts";
import { LEVEL_COLORS, levelColorClass } from "../../src/features/settingsKit/levelColors.ts";
import { citationPlace, readableCitation, sectionPath } from "../../src/features/workspaceKnowledge/citationText.ts";

test("a device login lasts between one hour and 365 days", () => {
  for (const value of ["1h", "12h", " 90D ", "365d", "8760h"]) assert.equal(validityError(value), "", value);
  for (const value of ["", "0h", "never", "1.5d", "12"]) {
    assert.equal(validityError(value), "Enter hours or days, for example 12h, 1d or 90d.", value);
  }
  for (const value of ["366d", "8761h"]) assert.equal(validityError(value), "Between 1h and 365d.", value);
});

test("external entries without an own group are grouped by label in their order", () => {
  const entry = (group, key) => ({ group, key, label: key, icon: null, onSelect() {} });
  const entries = [entry("Rules", "a"), entry("Build", "b"), entry("Clients", "c"), entry("Rules", "d")];
  assert.deepEqual(externalOnlyGroups(entries, ["Build"]), [
    { label: "Rules", entries: [entries[0], entries[3]] },
    { label: "Clients", entries: [entries[2]] },
  ]);
  assert.deepEqual(externalOnlyGroups([], ["Build"]), []);
});

test("known level colours keep their class and unknown ones show the custom colour", () => {
  for (const color of LEVEL_COLORS) assert.equal(levelColorClass(color), `sk-c-${color}`);
  for (const color of [undefined, null, "", "purple"]) assert.equal(levelColorClass(color), "sk-c-custom");
});

test("citation text drops the revision and a title that is already shown", () => {
  assert.equal(readableCitation("Guide (rev 1, p. 7)"), "Guide (p. 7)");
  assert.equal(readableCitation("Guide (p. 7, rev 3)"), "Guide (p. 7)");
  assert.equal(readableCitation("Guide (rev 2)"), "Guide");
  assert.equal(citationPlace("Guide (p. 7)", "Guide"), "p. 7");
  assert.equal(citationPlace("Other (p. 7)", "Guide"), "Other (p. 7)");
  assert.equal(sectionPath("Guide > Setup > Ports", "Guide"), "Setup > Ports");
  assert.equal(sectionPath("Setup", "Guide"), "Setup");
});
