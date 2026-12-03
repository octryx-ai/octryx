import assert from "node:assert/strict";
import { test } from "node:test";

import {
  emptyEntry,
  glossaryBody,
  glossaryPath,
  glossarySaveError,
  readGlossary,
} from "../../src/admin/components/workspaceSettings/glossaryModel.ts";

test("the server's entries become drafts and drafts become the body again", () => {
  const drafts = readGlossary({ entries: [
    { term: "Request", definition: "A customer ask.", synonyms: ["Client ask", "Ask"], avoid: ["ticket"],
      maps_to: { source: "jsm", field: "kind", value: "Service request", verified: false } },
    { term: "Build", synonyms: [], avoid: [], maps_to: null }] });
  assert.equal(drafts[0].synonyms, "Client ask, Ask");
  assert.equal(drafts[0].verified, false);
  assert.equal(drafts[1].verified, null);
  assert.deepEqual(glossaryBody([...drafts, emptyEntry()]), { entries: [
    { term: "Request", definition: "A customer ask.", synonyms: ["Client ask", "Ask"], avoid: ["ticket"],
      maps_to: { source: "jsm", field: "kind", value: "Service request" } },
    { term: "Build", definition: "", synonyms: [], avoid: [] }] });
  assert.equal(glossaryPath("w 1"), "/api/v1/admin/workspaces/w%201/glossary");
});

test("a half-filled mapping is sent so the server refuses it by name, never dropped", () => {
  const half = { ...emptyEntry(), term: "Request", source: "jsm" };
  assert.deepEqual(glossaryBody([half]).entries[0].maps_to, { source: "jsm", field: "kind", value: "" });
  assert.deepEqual(glossaryBody([{ ...emptyEntry(), term: "Request", value: "Service request" }]).entries[0].maps_to,
    { source: "", field: "kind", value: "Service request" });
});

test("a refused save says why", () => {
  assert.match(glossarySaveError({ status: 403 }), /admins and owners/);
  assert.equal(glossarySaveError({ status: 422, message: "'x': no source named 'y' is connected here." }),
    "'x': no source named 'y' is connected here.");
  assert.match(glossarySaveError(new Error("boom")), /could not be saved/);
});
