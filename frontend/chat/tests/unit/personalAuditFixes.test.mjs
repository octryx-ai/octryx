// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/personalAuditFixes.test.mjs
// UX audit: the server's fixed sentences read in German, and My settings keeps its tabs and columns on a phone.
import assert from "node:assert/strict";
import fs from "node:fs";
import { test } from "node:test";
import { reasonText } from "../../src/chat/setup/setupGuideText.ts";
import { platformDescriptionText, verificationDetailText } from "../../src/features/profile/linkedAccountsText.ts";

const read = (file) => fs.readFileSync(new URL(`../../src/${file}`, import.meta.url), "utf8");

test("setup reasons: a fixed sentence is translated, one that names a model stays as sent", () => {
  const blocked = "No model is allowed for this Workspace, so its agents cannot answer.";
  assert.equal(reasonText("en", blocked), blocked);
  assert.match(reasonText("de", blocked), /^Für diesen Arbeitsbereich ist kein Modell erlaubt\./);
  assert.equal(reasonText("de", "Gemma 4 is #1 but not cleared."), "Gemma 4 is #1 but not cleared.");
});

test("linked accounts: platform hints and check details are translated", () => {
  assert.equal(platformDescriptionText("en", "Your Jira Server username."), "Your Jira Server username.");
  assert.equal(platformDescriptionText("de", "Your Jira Server username."), "Ihr Benutzername auf dem Jira Server.");
  assert.equal(platformDescriptionText("de", "Another hint"), "Another hint");
  assert.equal(verificationDetailText("de", "GitHub knows this account"), "GitHub kennt dieses Konto");
  assert.equal(verificationDetailText("de", "the Workspace's connection (search_jira_users) does not know this account"),
    "Die Verbindung des Arbeitsbereichs (search_jira_users) kennt dieses Konto nicht");
});

test("on a phone My settings keeps its pages as a row of tabs as high as its content", () => {
  const narrow = read("styles/chat/admin-panel-narrow.css");
  assert.match(narrow, /\.admin-panel--personal \{\s*grid-template-rows: auto auto minmax\(0, 1fr\);/);
  assert.match(narrow, /\.admin-panel--personal \.admin-panel__tab-tree \{\s*display: flex;\s*flex-wrap: wrap;/);
});

test("on a phone each notification channel is a block with its switch on the first line", () => {
  const css = read("features/notifications/problemAlerts.css");
  assert.match(css, /@media \(max-width: 760px\) \{\s*\.my-alerts \.ds-table \{/);
  assert.match(css, /\.ds-table__td:nth-child\(4\) \{ grid-area: 1 \/ 2; \}/);
  assert.match(read("chat/notifications/MyNotificationsPage.tsx"), /className="admin-panel__card my-alerts"/);
});
