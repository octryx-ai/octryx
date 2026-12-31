import { identityName } from "../../../providers/workSources";
import { useState } from "react";

import { hasConnector } from "../../../features/connectors/connectorPresence";
import { useInstalledConnectors, type InstalledConnectorsState } from "../../../features/connectors/installedConnectors";
import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { text, useLocale } from "../../../i18n/index";
import { LoadingState } from "../../../layout/LoadingState";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import type { WorkItem } from "../workItemTypes";
import { IDENTITY_SOURCE, identityOptions, myWorkGap, myWorkMessage, noIdentityGap, type MyWorkGap } from "./myWorkModel";
import type { MyWork } from "./useMyWork";

// My work | All items, and the explicit identity choice (myWorkModel.ts). The person picks their source account
// from the people the Workspace's source items are assigned to; nothing is guessed from e-mail or name.

export function WorkScopeSwitch({ myWork }: { myWork: MyWork }) {
  const locale = useLocale();
  const { state, scope, setScope, setChanging } = myWork;
  const showsIdentity = scope === "mine" && state.kind === "set";
  // A saved identity keeps filtering the items; it is named after its system and changed only while that is installed.
  const hasIdentity = hasConnector(useInstalledConnectors(showsIdentity), IDENTITY_SOURCE);
  return (
    <div className="work-items__scope" data-testid="work-scope">
      <SegmentedTabs label={text(locale, "Which items", "Welche Vorgänge")} idPrefix="work-scope" value={scope}
        onChange={(key) => setScope(key as typeof scope)}
        tabs={[{ key: "mine", label: text(locale, "My work", "Meine Arbeit") }, { key: "all", label: text(locale, "All items", "Alle Vorgänge") }]} />
      {scope === "mine" && state.kind === "set" ? (
        <span className="work-run-start__hint" data-testid="work-scope-identity">
          {`${hasIdentity ? text(locale, `You in ${identityName}`, `Sie in ${identityName}`) : text(locale, "You", "Sie")}: ${state.identity.displayName}`}{" "}
          {hasIdentity ? <button type="button" className="work-area__button" onClick={() => setChanging(true)}>{text(locale, "Change", "Ändern")}</button> : null}
        </span>
      ) : null}
    </div>
  );
}

function SavedChoiceActions({ myWork }: { myWork: MyWork }) {
  const locale = useLocale();
  const { state, busy, clear, setChanging } = myWork;
  if (state.kind !== "set") return null;
  return (
    <>
      <button type="button" className="work-area__button" onClick={() => setChanging(false)}>{text(locale, "Cancel", "Abbrechen")}</button>
      <button type="button" className="work-area__button" disabled={busy} onClick={() => void clear()}>
        {text(locale, "Forget my choice", "Meine Auswahl vergessen")}
      </button>
    </>
  );
}

function ShowAllButton({ myWork }: { myWork: MyWork }) {
  const locale = useLocale();
  return (
    <button type="button" className="work-area__button" onClick={() => myWork.setScope("all")}>
      {text(locale, "Show all items", "Alle Vorgänge anzeigen")}
    </button>
  );
}

function MyWorkGapPanel({ myWork, gap, installed }: { myWork: MyWork; gap: MyWorkGap; installed?: InstalledConnectorsState }) {
  const locale = useLocale();
  return (
    <div className="work-empty" data-testid="work-my-work">
      <div className="work-empty__eyebrow">{text(locale, "My work", "Meine Arbeit")}</div>
      <h2>{gap.title}</h2>
      <p>{gap.body}</p>
      {installed ? <InstalledConnectorsNotice installed={installed} /> : null}
      <div className="work-empty__actions">
        <SavedChoiceActions myWork={myWork} />
        <ShowAllButton myWork={myWork} />
      </div>
    </div>
  );
}

function PersonPicker({ myWork, items }: { myWork: MyWork; items: WorkItem[] }) {
  const locale = useLocale();
  const { state, busy, choose } = myWork;
  const people = identityOptions(items);
  const [accountId, setAccountId] = useState(state.kind === "set" ? state.identity.accountId : "");
  return (
    <div className="work-run-start">
      <label className="admin-panel__field">
        <span>{text(locale, `You in ${identityName}`, `Sie in ${identityName}`)}</span>
        <select className="admin-panel__input" value={accountId} disabled={busy} data-testid="work-my-work-person"
          onChange={(event) => setAccountId(event.target.value)}>
          <option value="">{text(locale, "Choose a person", "Person auswählen")}</option>
          {people.values.map((value) => (
            <option key={value} value={value}>{people.labels[value]}</option>
          ))}
        </select>
      </label>
      <div className="work-run-start__actions">
        <button type="button" data-testid="work-my-work-save"
          className={`work-area__button${accountId ? " work-area__button--primary" : ""}`}
          disabled={busy || !accountId} onClick={() => void choose(accountId)}>
          {busy ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Use this person", "Diese Person verwenden")}
        </button>
        {!accountId ? <span className="work-run-start__hint">{text(locale, "Choose a person first", "Zuerst eine Person auswählen")}</span> : null}
        <SavedChoiceActions myWork={myWork} />
      </div>
    </div>
  );
}

/** Shown instead of the items while My work cannot show any: the choice, or why it is not possible here. */
export function WorkMyWorkPanel({ myWork, items }: { myWork: MyWork; items: WorkItem[] }) {
  const locale = useLocale();
  const { state, retry, changing } = myWork;
  const gap = myWorkGap(items, state, locale);
  const choosing = state.kind === "unset" || (state.kind === "set" && changing);
  // The choice is one of a connector's people, so it is offered only while that connector is installed.
  const offersPeople = choosing && !gap;
  const installed = useInstalledConnectors(offersPeople);
  if (state.kind === "loading" || (offersPeople && installed.status === "loading")) {
    return <LoadingState label={text(locale, "your work items", "Ihre Vorgänge")} variant="cards" rows={3} />;
  }
  if (gap) return <MyWorkGapPanel myWork={myWork} gap={gap} />;
  if (offersPeople && !hasConnector(installed, IDENTITY_SOURCE)) {
    return <MyWorkGapPanel myWork={myWork} gap={noIdentityGap(locale)} installed={installed} />;
  }
  return (
    <div className="work-empty" data-testid="work-my-work">
      <div className="work-empty__eyebrow">{text(locale, "My work", "Meine Arbeit")}</div>
      <h2>{choosing ? text(locale, `Who are you in ${identityName}?`, `Wer sind Sie in ${identityName}?`)
        : text(locale, "My work is not available", "Meine Arbeit ist nicht verfügbar")}</h2>
      <p>{myWorkMessage(choosing ? { kind: "unset" } : state, locale)}</p>
      {choosing ? <PersonPicker myWork={myWork} items={items} /> : null}
      <div className="work-empty__actions">
        {state.kind === "error" ? (
          <button type="button" className="work-area__button" onClick={retry}>{text(locale, "Try again", "Erneut versuchen")}</button>
        ) : null}
        <ShowAllButton myWork={myWork} />
      </div>
    </div>
  );
}
