import { identityPack } from "../../providers/workSources";
import { text, useLocale } from "../../i18n/index";
import { hasConnector } from "../connectors/connectorPresence";
import { useInstalledConnectors } from "../connectors/installedConnectors";
import { InstalledConnectorsNotice } from "../connectors/InstalledConnectorsNotice";
import { LinkedAccountRow } from "./LinkedAccountRow";
import { offeredRows } from "./linkedAccountsModel";
import { useLinkedAccountsState } from "./linkedAccountsState";
import { accountNoticeText, accountProblemText } from "./linkedAccountsText";
import "./linkedAccounts.css";

// Linked accounts of one user (`userId` "me" in Profile, a user id in Settings → User accounts). Reviewer, author
// and assignee resolution read these accounts only; a Workspace's connection verifies them.
export function LinkedAccountsPanel({ userId, ownAccounts }: { userId: string; ownAccounts: boolean }) {
  const locale = useLocale();
  const state = useLinkedAccountsState(userId);
  const { data, problem, notice, workspaceId, setWorkspaceId } = state;
  const installed = useInstalledConnectors();
  const rows = data ? offeredRows(data, installed) : [];
  const whose = ownAccounts ? "your" : "this user's";
  const title = text(locale, "Linked accounts", "Verknüpfte Konten");

  return (
    <section className="admin-panel__card linked-accounts" aria-label={title}>
      <div className="admin-panel__section-header"><span>{title}</span></div>
      <p className="admin-panel__hint">
        {text(locale,
          `Pull requests ask ${whose} linked account to review, and Work items assigned to it count as ${whose}. A Workspace's connection verifies an account.`,
          ownAccounts
            ? "Pull Requests fragen Ihr verknüpftes Konto für Reviews an, und ihm zugewiesene Arbeitselemente zählen als Ihre. Die Verbindung eines Arbeitsbereichs bestätigt ein Konto."
            : "Pull Requests fragen das verknüpfte Konto dieser Person für Reviews an, und ihm zugewiesene Arbeitselemente werden dieser Person zugeordnet. Die Verbindung eines Arbeitsbereichs bestätigt ein Konto.")}
      </p>
      {problem ? <p className="work-area__error" role="alert">{accountProblemText(locale, problem)}</p> : null}
      {notice ? <p className="linked-accounts__notice" role="status">{accountNoticeText(locale, notice)}</p> : null}
      {data === null && !problem ? (
        <p className="admin-panel__hint" role="status">
          {text(locale, "Loading linked accounts…", "Verknüpfte Konten werden geladen…")}
        </p>
      ) : null}
      {data ? (
        <>
          <label className="admin-panel__field linked-accounts__workspace">
            <span>{text(locale, "Workspace that verifies accounts", "Arbeitsbereich, der Konten bestätigt")}</span>
            <select value={workspaceId} onChange={(event) => setWorkspaceId(event.target.value)}
              disabled={data.workspaces.length === 0}>
              {data.workspaces.length === 0 ? (
                <option value="">{text(locale, "No Workspace available", "Kein Arbeitsbereich verfügbar")}</option>
              ) : null}
              {data.workspaces.map((workspace) => (
                <option key={workspace.id} value={workspace.id}>{workspace.name}</option>
              ))}
            </select>
          </label>
          <ul className="linked-accounts__list">
            {rows.map(({ platform, account, offered }) => (
              <LinkedAccountRow key={platform.platform} state={state} platform={platform} account={account} offered={offered}
                byEmail={Boolean(identityPack && hasConnector(installed, identityPack.key))} />
            ))}
          </ul>
          <InstalledConnectorsNotice installed={installed} none={!rows.length} />
        </>
      ) : null}
    </section>
  );
}
