// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/areaDirectory.test.mjs
import assert from "node:assert/strict";
import { test } from "node:test";
import { areaDirectory, searchDestinations } from "../../src/chat/areaDirectory.ts";
import { getWorkspaceDestinations } from "../../src/chat/workspaceDestinations.ts";

const found = (items, query) => searchDestinations(items, query).map((item) => item.area);

test("the directory offers what the role is offered; the language changes only the names", () => {
  for (const isAdmin of [false, true]) {
    for (const canReadWork of [false, true]) {
      const offered = getWorkspaceDestinations(isAdmin, canReadWork);
      assert.deepEqual(areaDirectory(isAdmin, canReadWork, "en"), offered);
      const german = areaDirectory(isAdmin, canReadWork, "de");
      assert.deepEqual(german.map((item) => [item.area, item.adminTab]), offered.map((item) => [item.area, item.adminTab]));
    }
  }
  assert.deepEqual(areaDirectory(true, true, "de").map((item) => item.label), ["Chat", "Wissen", "Arbeit", "Coding",
    "Agenten", "Workflows", "Betrieb", "Administration", "Meine Einstellungen", "Einrichtungsanleitung"]);
});

test("search finds an area by either language, its id and its page id, whatever language is shown", () => {
  for (const locale of ["en", "de"]) {
    const items = areaDirectory(true, true, locale);
    assert.deepEqual(found(items, "Wissen"), ["knowledge"]);
    assert.deepEqual(found(items, "knowledge"), ["knowledge"]);
    assert.deepEqual(found(items, "  BETRIEB "), ["operations"]);
    assert.deepEqual(found(items, "personal"), ["personal"]);
    assert.deepEqual(found(items, "workflowList"), ["workflows"]);
    assert.deepEqual(found(items, "settings my"), ["personal"], "every word, in any order");
    assert.deepEqual(found(items, "work"), ["work", "workflows"], "in the order of the menu");
    assert.deepEqual(found(items, "nothing like this"), []);
  }
});

test("an empty query keeps every item; a search never adds an area the role is not offered", () => {
  const member = areaDirectory(false, false, "en");
  assert.deepEqual(searchDestinations(member, "  "), member);
  for (const query of ["admin", "Betrieb", "operations", "Arbeit", "workflows"]) assert.deepEqual(found(member, query), [], query);
  assert.deepEqual(searchDestinations([], "chat"), []);
});
