// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/rulesPagesLocalized.test.mjs
// The rule pages of Admin in German: classification matrix, content security and command safety. English stays the
// default, and on a phone every matrix cell carries the name of its level.
import assert from "node:assert/strict";
import fs from "node:fs";
import path from "node:path";
import { test } from "node:test";
import { createElement } from "react";

import { SRC, act, byTestId, render, text, workModules } from "./workLocaleSupport.mjs";

const COMPONENTS = "admin/components";
const levels = [
  { key: "open", label: "Open", description: "", color: null },
  { key: "team", label: "Team", description: "", color: null },
];
const rules = { seat_allowed: true, device_runs_allowed: true };
const stored = levels.map((level) => ({ level: level.key, rules }));

function renderMatrix(modules, locale) {
  const { ClassificationMatrix } = modules.load(`${COMPONENTS}/dataClassification/ClassificationMatrix.tsx`);
  const { matrixRows } = modules.load(`${COMPONENTS}/dataClassification/classificationMatrixRows.ts`);
  const draft = [stored[0], { level: "team", rules: { ...rules, seat_allowed: false } }];
  return render(createElement(ClassificationMatrix, { levels, rows: matrixRows(["jira"], locale), rules: draft, published: stored, onCell: () => {} }));
}

test("classification matrix: English by default, German on request, each cell names its level", () => {
  const modules = workModules();
  const english = renderMatrix(modules, "en");
  assert.equal(text(byTestId(english.root, "matrix-cell-seat-team")[0]), "Off");
  assert.match(text(byTestId(english.root, "matrix-row-seat")[0]), /was Allowed/);
  act(() => english.unmount());

  modules.speak("de");
  const german = renderMatrix(modules, "de");
  assert.equal(text(byTestId(german.root, "matrix-cell-seat-team")[0]), "Aus");
  assert.match(text(byTestId(german.root, "matrix-row-seat")[0]), /vorher Erlaubt/);
  assert.match(text(german.root), /1 von \d+ Regeln weichen von der veröffentlichten Richtlinie ab/);
  const cells = byTestId(german.root, "matrix-row-seat")[0].findAll((node) => node.type === "td");
  assert.deepEqual(cells.map((cell) => cell.props["data-label"]), ["Open", "Team"]);
  act(() => german.unmount());
});

test("classification matrix: the phone layout drops the fixed width and hides no overflow", () => {
  const css = fs.readFileSync(path.join(SRC, COMPONENTS, "dataClassification/classification-matrix.css"), "utf8");
  assert.match(css, /\.sk-matrix\.classification-matrix \{[^}]*min-width: 0/);
  assert.match(css, /content: attr\(data-label\)/);
  assert.doesNotMatch(css, /overflow: hidden/);
});

test("classification words: the draft bar and an added rule in German", () => {
  const { load } = workModules();
  const { draftBarText, versionErrorText } = load(`${COMPONENTS}/dataClassification/classificationVersionsModel.ts`);
  assert.equal(draftBarText({ publishedVersion: 3, draft: null }, "de"), "Keine Änderungen gegenüber der veröffentlichten Version 3");
  assert.equal(versionErrorText({ status: 409, code: "classification_draft_missing" }, "de"), "Nicht ausgeführt: es gibt keinen offenen Entwurf.");
  const { effectRuleSentence } = load(`${COMPONENTS}/dataClassification/classificationEffectsModel.ts`);
  assert.equal(effectRuleSentence({ effect: "web_search", param: "off", from_level: "team" }, [{ key: "web_search", label: "Web search" }], () => "Team", "de"),
    "In Arbeitsbereichen ab Stufe Team gilt: Websuche ist aus. Unterhalb von Team ändert sich nichts.");
});

test("content security words: known keys in German, unknown ones as the server sent them", () => {
  const { load } = workModules();
  const words = load(`${COMPONENTS}/contentSecurity/contentSecurityText.ts`);
  assert.equal(words.placeText({ key: "prompt", label: "User prompt" }, "en"), "User prompt");
  assert.equal(words.placeText({ key: "prompt", label: "User prompt" }, "de"), "Benutzerprompt");
  assert.equal(words.placeText({ key: "later", label: "Later place" }, "de"), "Later place");
  assert.equal(words.outcomeText({ outcome: "none", text: "Not scanned" }, "de"), "Nicht geprüft");
  assert.equal(words.outcomeText({ outcome: "refuse", text: "" }, "de"), "Nicht gemeldet");
  assert.equal(words.categoryText("pii", "x", "de"), "Personenbezogene Daten");
});

test("command safety words: fixed checks, problems and refusals in German", () => {
  const { load } = workModules();
  const { checkLabel, outcomeText } = load(`${COMPONENTS}/commandSafety/commandSafetyText.ts`);
  assert.equal(checkLabel({ key: "llm_risk", label: "AI risk review" }, "de"), "KI-Risikoprüfung");
  assert.equal(checkLabel({ key: "later", label: "Later check" }, "de"), "Later check");
  assert.equal(outcomeText("ask", "de"), "Eine Person fragen");
  const { saveErrorText } = load(`${COMPONENTS}/commandSafety/commandSafetyModel.ts`);
  assert.equal(saveErrorText({ code: "command_safety_no_check" }, "de"), "Nicht gespeichert: mindestens eine Prüfung muss eingeschaltet bleiben.");
});
