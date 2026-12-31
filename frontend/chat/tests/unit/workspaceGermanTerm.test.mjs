// Run: node --import ./tests/unit/register-ts.mjs --test tests/unit/workspaceGermanTerm.test.mjs
//
// German has one word for a Workspace, "Arbeitsbereich", on every localized surface.
import assert from "node:assert/strict";
import { test } from "node:test";

import { act, load, noop, render, text } from "./renderGuardHarness.mjs";

test("the chat list's scope switch uses the word of the Workspace switch", async () => {
  const i18n = load("i18n/index.ts");
  i18n.setLocale("de");
  const { ThreadScopeToggle } = load("chat/ThreadScopeToggle.tsx", { index: i18n });
  const label = async (props) => {
    const view = await render(ThreadScopeToggle,
      { allWorkspaces: false, hiddenChats: 2, hiddenWorkspaces: 1, workspaceName: "", onChange: noop, ...props });
    const shown = text(view.root);
    act(() => view.unmount());
    return shown;
  };
  assert.equal(await label({}), "Alle Arbeitsbereiche · 2 weitere Chats");
  assert.equal(await label({ allWorkspaces: true }), "Nur dieser Arbeitsbereich");
  assert.equal(await label({ allWorkspaces: true, workspaceName: "Workspace North" }), "Nur Workspace North", "a name stays as written");
});

test("the German catalogs say Arbeitsbereich and never Workspace", () => {
  const { emptyThreadListText } = load("chat/threadScope.ts");
  const { pageLabel } = load("chat/areaNavigationModel.ts");
  const { choiceCopy } = load("chat/composer/composerChoiceCopy.ts");
  const { noticeCopy, roleNoticeHint } = load("chat/composer/composerNoticeCopy.ts");
  const { workspaceHintText } = load("chat/emptyStateCopy.ts");
  const { engineDescription, personalOptionText } = load("features/engines/engineText.ts");
  const { accountProblemText } = load("features/profile/linkedAccountsText.ts");
  const { allWorkspacesText } = load("mobile/mobileChatText.ts");
  const { knownText } = load("mobile/knownChatText.ts");
  const effective = { engine: "codex", source: "workspace", workspaceDefault: "codex", personChoice: null };
  const german = [
    emptyThreadListText("", { hiddenChats: 1, workspaceName: "" }, "de"),
    emptyThreadListText("x", { hiddenChats: 1, workspaceName: "Cedar" }, "de"),
    pageLabel("de", { id: "admin:workspaces", label: "Workspaces" }),
    choiceCopy("de").unavailableHere,
    choiceCopy("de").workflowUnavailable,
    noticeCopy("de").noTools(""),
    roleNoticeHint({ kind: "empty", text: "", workspace: "", hint: "" }, "de"),
    workspaceHintText("", "", "de"),
    engineDescription("codex", "de"),
    personalOptionText("de", { value: "", label: "Workspace default" }, effective).title,
    accountProblemText("de", { kind: "verify_workspace" }),
    allWorkspacesText("de"),
    knownText("de", "the job ran longer than the Workspace allows"),
  ];
  for (const sentence of german) {
    assert.match(sentence, /Arbeitsbereich/);
    assert.doesNotMatch(sentence, /Workspace/);
  }
});

test("German account and device messages keep the words around Arbeitsbereich separate", () => {
  const { accountProblemText } = load("features/profile/linkedAccountsText.ts");
  const { knownText } = load("mobile/knownChatText.ts");
  const reason = (code) => accountProblemText("de", { kind: "refused", error: { code } });
  assert.equal(reason("project_not_found"), "Dieser Arbeitsbereich existiert nicht, oder Sie sind dort nicht Mitglied.");
  assert.equal(reason("needs_configuration"), "Dieser Arbeitsbereich hat keine Verbindung, die dieses Konto prüfen kann.");
  assert.equal(knownText("de", "the Workspace does not allow the seat profile"), "der Arbeitsbereich erlaubt das Abo-Profil nicht");
  assert.equal(knownText("de", "the Workspace does not allow Codex with a ChatGPT subscription"),
    "der Arbeitsbereich erlaubt Codex mit einem ChatGPT-Abo nicht");
});
