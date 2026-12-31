import assert from "node:assert/strict";
import { test } from "node:test";
import { sessionCardFacts } from "../../src/chat/coding/codingQueuePresenter.ts";

const validation = (recorded, passed, failed, unrecognized = 0, planned = 0) => ({
  planned,
  results: { recorded, passed, failed, unrecognized },
  toolCalls: { recorded: null, failed: null },
});
const review = (status, cause) => (status === "unavailable"
  ? { status, cause }
  : { status, reason: "", planId: "p1", planVersion: 1 });
const session = (overrides = {}) => ({
  repositories: ["core"],
  blockerCount: 0,
  recordedEvidenceCount: 2,
  pullRequests: [],
  validation: validation(2, 2, 0, 0, 1),
  review: review("pass"),
  ...overrides,
});
const fact = (index, overrides) => sessionCardFacts(session(overrides), "de").split(" · ")[index];

test("the English card facts stay exactly as they were, with and without a locale", () => {
  const english = "core · 0 blockers · 2 recorded evidence · 0 PRs · 2 recorded results, all passed · 1 check planned · " +
    "Work review: approved (not PR readiness)";
  assert.equal(sessionCardFacts(session()), english);
  assert.equal(sessionCardFacts(session(), "en"), english);
  assert.equal(
    sessionCardFacts(session({ repositories: [], review: review("unavailable", "not_loaded"), validation: validation(null, null, null, null) }), "en"),
    "Repository not planned yet · 0 known blockers (work review unknown) · 2 recorded evidence · 0 PRs · " +
      "No validation results recorded · Work review: unavailable",
  );
});

test("the German card facts are complete and keep the repository name", () => {
  assert.equal(
    sessionCardFacts(session(), "de"),
    "core · 0 Hindernisse · 2 erfasste Nachweise · 0 PRs · 2 erfasste Ergebnisse, alle bestanden · 1 Prüfung geplant · " +
      "Arbeitsprüfung: freigegeben (keine Aussage zur PR-Bereitschaft)",
  );
  assert.equal(fact(0, { repositories: [] }), "Repository noch nicht geplant");
  assert.equal(fact(2, { recordedEvidenceCount: 1 }), "1 erfasster Nachweis");
  assert.equal(fact(3, { pullRequests: ["1"] }), "1 PR");
});

test("German blockers are only known ones while the work review is unavailable", () => {
  const unknown = review("unavailable", "not_loaded");
  assert.equal(fact(1, { blockerCount: 1 }), "1 Hindernis");
  assert.equal(fact(1, { review: unknown }), "0 bekannte Hindernisse (Arbeitsprüfung unbekannt)");
  assert.equal(fact(1, { blockerCount: 1, review: unknown }), "1 bekanntes Hindernis (Arbeitsprüfung unbekannt)");
});

test("German validation keeps every outcome apart, with unreadable entries and planned checks", () => {
  const german = (evidence) => sessionCardFacts(session({ validation: evidence }), "de").split(" · ").slice(4, -1).join(" · ");
  assert.equal(german(validation(null, null, null, null, 2)), "Keine Validierungsergebnisse erfasst · 2 Prüfungen geplant");
  assert.equal(german(validation(0, 0, 0)), "0 Validierungsergebnisse erfasst");
  assert.equal(german(validation(1, 1, 0)), "1 erfasstes Ergebnis, alle bestanden");
  assert.equal(german(validation(1, 0, 1)), "1 von 1 erfassten Ergebnis fehlgeschlagen");
  assert.equal(german(validation(3, 2, 1)), "1 von 3 erfassten Ergebnissen fehlgeschlagen");
  assert.equal(
    german(validation(3, 1, 0, 2, 1)),
    "3 erfasste Ergebnisse (1 bestanden, 0 fehlgeschlagen, 2 ohne Ausgang) · 2 unlesbare Einträge · 1 Prüfung geplant",
  );
  assert.match(german(validation(1, 0, 0, 1)), / · 1 unlesbarer Eintrag$/);
});

test("German work review names every verdict and why it is unavailable", () => {
  const german = (value) => fact(-1 + sessionCardFacts(session({ review: value }), "de").split(" · ").length, { review: value });
  assert.equal(german(review("block")), "Arbeitsprüfung: Änderungen angefordert oder abgelehnt");
  assert.equal(german(review("review_required")), "Arbeitsprüfung: unvollständig");
  assert.equal(german(review("missing")), "Arbeitsprüfung: keine Entscheidung erfasst");
  assert.equal(german(review("unavailable", "refreshing")), "Arbeitsprüfung: wird nach der neuen Entscheidung aktualisiert…");
  assert.equal(german(review("unavailable", "refresh_failed")),
    "Arbeitsprüfung: nicht verfügbar, die Aktualisierung nach der neuen Entscheidung ist fehlgeschlagen");
  assert.equal(german(review("unavailable", "invalid")), "Arbeitsprüfung: nicht verfügbar");
});
