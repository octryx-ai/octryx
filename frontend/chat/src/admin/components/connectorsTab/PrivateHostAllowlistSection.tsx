import { useState } from "react";
import { text as t, useLocale } from "../../../i18n/index";
import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { useInstalledConnectors } from "../../../features/connectors/installedConnectors";
import { isInstalled } from "../../config/installedProviders";
import { useAdminPrivateHostAllowlist } from "../../hooks/useAdminPrivateHostAllowlist";
import { PrivateHostConnectionCard } from "./PrivateHostConnectionCard";
import "../automation/automationPages.css";
import {
  connectionLabel,
  partitionAllowlistDrafts,
  type PrivateHostDraft,
} from "./privateHostAllowlistModel";
import { LoadingState } from "../../../layout/LoadingState";

// The one allowlisted connection that is no connector.
const OUTBOUND_WEBHOOK = "outbound_webhook";

type PrivateHostAllowlistSectionProps = {
  /** Tool names of configured connectors; their connection types get a form. */
  configuredConnectors: string[];
};

// Opens the form of a connection type that is not listed yet.
function AddConnectionTypeForm({
  hidden,
  choice,
  onChoice,
  onAdd,
}: {
  hidden: PrivateHostDraft[];
  choice: string;
  onChoice: (connection: string) => void;
  onAdd: () => void;
}) {
  const locale = useLocale();
  return (
    <form
      className="admin-panel__toolbar"
      onSubmit={(event) => {
        event.preventDefault();
        if (choice) onAdd();
      }}
    >
      <label htmlFor="private-host-add-type" className="admin-panel__form-label">
        {t(locale, "Connection type", "Verbindungstyp")}
      </label>
      <select
        id="private-host-add-type"
        className="admin-panel__input"
        value={choice}
        onChange={(event) => onChoice(event.target.value)}
      >
        <option value="">{t(locale, "Select a connection type", "Verbindungstyp auswählen")}</option>
        {hidden.map((draft) => (
          <option key={draft.connection} value={draft.connection}>
            {connectionLabel(draft.connection)}
          </option>
        ))}
      </select>
      <button
        type="submit"
        className="admin-panel__action-btn"
        disabled={!choice}
      >
        {t(locale, "Add on-prem host", "Lokalen Host hinzufügen")}
      </button>
    </form>
  );
}

export function PrivateHostAllowlistSection({
  configuredConnectors,
}: PrivateHostAllowlistSectionProps) {
  const locale = useLocale();
  const state = useAdminPrivateHostAllowlist();
  const [opened, setOpened] = useState<string[]>([]);
  const [choice, setChoice] = useState("");
  const installed = useInstalledConnectors();
  // Entries stored for a connector that is not installed stay on the server; they are neither shown nor saved here.
  const drafts = state.drafts.filter((draft) => draft.connection === OUTBOUND_WEBHOOK || isInstalled(installed, draft.connection));
  const { shown, hidden } = partitionAllowlistDrafts(drafts, configuredConnectors, opened);

  return (
    // A collapsed section; no Reload (it silently discarded unsaved entries).
    <details className="automation-details" aria-labelledby="private-host-allowlist-title">
      <summary id="private-host-allowlist-title">
        {t(locale, "Private hosts (on-premises systems)", "Private Hosts (lokale Systeme)")}
        {drafts.some((draft) => draft.saved.length)
          ? ` · ${drafts.reduce((sum, draft) => sum + draft.saved.length, 0)} ${t(locale, "allowed", "erlaubt")}` : ""}
      </summary>
      {state.loadError ? (
        <div className="admin-panel__error">{t(locale, "The allowlist could not be loaded.", "Die Liste erlaubter Hosts konnte nicht geladen werden.")}</div>
      ) : null}
      {state.loading && state.drafts.length === 0 ? (
        <LoadingState label={locale === "de" ? "die Zulassungsliste" : "the allowlist"} rows={2} />
      ) : null}
      <InstalledConnectorsNotice installed={installed} />
      {!state.loading && installed.status === "ready" && shown.length === 0 && !state.loadError ? (
        <div className="admin-panel__empty-state">{t(locale, "No on-prem hosts are allowed.", "Keine lokalen Hosts sind erlaubt.")}</div>
      ) : null}
      {shown.map((draft) => (
        <PrivateHostConnectionCard
          key={draft.connection}
          draft={draft}
          state={state}
        />
      ))}
      {hidden.length > 0 ? (
        <AddConnectionTypeForm
          hidden={hidden}
          choice={choice}
          onChoice={setChoice}
          onAdd={() => {
            setOpened((current) => [...current, choice]);
            setChoice("");
          }}
        />
      ) : null}
    </details>
  );
}
