// WP-PRESIDIO P1c on a compose stack whose instance loads the German model (OCTRYX_NER_LANGUAGES=de, the acceptance
// harness with NER=1; the "ner" project runs only there). A Workspace admin opts in on Agents › Policy: German is the
// one language offered, person names act only once it is chosen. A platform model call (a flow drafted from words)
// with a German name then reaches the model masked; set to refuse, the call is refused and the model never sees it.
import { expect, test } from "@playwright/test";

import { password as adminPassword, username as adminName } from "./helpers.mjs";
import { apiAs, createPeople, createWorkspace, signIn } from "./support/nocode-setup.mjs";
import { modelControl } from "./support/nocode-words.mjs";

const BASE = process.env.OCTRYX_E2E_BASE_URL ?? "http://127.0.0.1:8000";
const NONCE = Date.now().toString(36);
const NAME = "Erika Brunner";
const words = (marker) => `NER${marker}${NONCE}: jeden Morgen um 8 Uhr eine Übersicht für ${NAME} über die offenen `
  + "Anfragen von gestern, bevor sie ins Team geht.";

test.describe.configure({ retries: 0 });
test.setTimeout(300_000);

test("person names are masked or refused on platform calls once the Workspace opts in", async ({ browser }) => {
  const model = modelControl(null);
  const admin = await apiAs(BASE, adminName, adminPassword);
  const me = await admin.ok("GET", "/api/v1/auth/me");
  const people = await createPeople(admin, `ner${NONCE}`);
  const workspaceId = await createWorkspace(admin, `Names ${NONCE}`, people, me.id);
  // Signed in after the browser step: a client idle through it would reuse a connection the server already closed.
  let wsadmin = null;
  const draft = (marker) => wsadmin.call("POST", "/api/v1/team-flows/generate",
    { workspace_id: workspaceId, description: words(marker) });
  const sentWith = async (marker) => (await model.calls()).filter((call) => String(call.sent ?? "").includes(`NER${marker}${NONCE}`));
  try {
    await test.step("the Workspace admin chooses German, then masks person names", async () => {
      const page = await signIn(browser, BASE, people.wsadmin);
      await page.goto(`/chat?area=agents&agents_view=policy&workspace_id=${workspaceId}`, { waitUntil: "domcontentloaded" });
      const ner = page.getByTestId("content-handling-ner");
      await expect(ner).toBeVisible();
      await expect(ner).toContainText("40 ms per KB");
      await expect(page.getByTestId("content-handling-ner-de")).toBeVisible();
      await expect(page.getByTestId("content-handling-ner-en"), "only the loaded model is offered").toHaveCount(0);
      await page.getByTestId("content-handling-action-person_name").selectOption("mask");
      await expect(page.getByTestId("content-handling-problem-person_name")).toContainText("languages");
      await page.getByTestId("content-handling-ner-de").check();
      await page.getByTestId("content-handling-ner-save").click();
      await expect(page.getByTestId("content-handling-ner-message")).toHaveText("Saved.");
      await page.getByTestId("content-handling-save-person_name").click();
      await expect(page.getByTestId("content-handling-message-person_name")).toHaveText("Saved.");
      await expect(page.getByTestId("content-handling-kind-person_name")).toContainText("Mask");
      await page.context().close();
    });

    wsadmin = await apiAs(BASE, people.wsadmin.username, people.wsadmin.password);
    await test.step("masked: the model gets the request without the name", async () => {
      const answer = await draft("MASK");
      expect(answer.status, answer.text).toBe(200);
      const seen = await sentWith("MASK");
      expect(seen.length, "the model was called").toBeGreaterThan(0);
      for (const call of seen) {
        expect(call.sent, "the name never reaches the model").not.toContain(NAME);
        expect(call.sent).toContain("offenen Anfragen");
        expect(call.sent).toMatch(/\[PERSON #\d+\]/);
      }
    });

    await test.step("refused: the call stops before the model", async () => {
      await wsadmin.ok("PUT", `/api/v1/workspaces/${workspaceId}/content-handling/person_name`, { action: "refuse" });
      const answer = await draft("REFUSE");
      expect([answer.status, answer.json?.detail?.code], `refused, not drafted: ${answer.text}`)
        .toEqual([422, "flow_description_refused"]);
      expect(answer.json.detail.policies).toEqual(["workspace:content-handling:person_name:refuse"]);
      expect(await sentWith("REFUSE"), "the model never sees the refused request").toHaveLength(0);
    });

    await test.step("languages stay while a kind acts", async () => {
      const cleared = await wsadmin.call("PUT", `/api/v1/workspaces/${workspaceId}/content-handling/ner-languages`, { languages: [] });
      expect([cleared.status, cleared.json?.detail?.code]).toEqual([409, "content_handling_ner_languages_in_use"]);
    });
  } finally {
    await Promise.all([admin.dispose(), wsadmin?.dispose()]);
  }
});
