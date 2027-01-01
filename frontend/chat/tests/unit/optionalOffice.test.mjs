import { serverArtifacts } from "../../src/mobile/mobileFilesArtifacts.ts";
import assert from "node:assert/strict";
import { test } from "node:test";
import { listAdminAreaTabRefs } from "../../src/features/navigation/adminPanelAreas.ts";
import { classifyArtifact } from "../../src/chat/artifactPreviewKind.ts";
import { officeAvailable } from "../../src/officeCapability.ts";

test("the core shell exposes no template page or document actions", () => {
  assert.equal(officeAvailable, false);
  assert.ok(!listAdminAreaTabRefs("admin").some(({ id }) => id === "corpIdentity"));
  for (const ext of ["docx", "xlsx", "pptx"]) {
    assert.equal(classifyArtifact({ path: "f." + ext, name: "f." + ext, mediaType: "" }), "generic");
  }
  assert.equal(classifyArtifact({ path: "f.pdf", name: "f.pdf", mediaType: "application/pdf" }), "pdf");
});

test("mobile still lists Office downloads without opening the Office inspector", () => {
  const files = serverArtifacts([{ toolEvents: [{ artifacts: [{ path: "notes.docx" }] }] }]);
  assert.equal(files[0].kind, "other");
});
