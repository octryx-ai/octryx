import { useState } from "react";
import { accessModeOf } from "../../../../features/workspaceKnowledge/connectorConfig";
import { connectorsApi } from "../../../../features/workspaceKnowledge/connectorsApi";
import type { AccessMode, SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { requestErrorText } from "./sourceErrorText";
import { accessModeLabel } from "./sourceWords";

const ACCESS_MODES: AccessMode[] = ["read_only", "read_write"];

// A Git repository read through a connection: its access mode, which an author changes here (read & write lets agents
// push, branch and open pull requests on it through the connection).
export function SourceAccessMode({ connector, workspaceId, editable, onChanged }: {
  connector: SourceConnector; workspaceId: string; editable: boolean; onChanged?: (connector: SourceConnector) => void;
}) {
  const locale = useLocale();
  const current = accessModeOf(connector) ?? "read_only";
  const [chosen, setChosen] = useState<AccessMode>(current);
  const [saving, setSaving] = useState(false);
  const [problem, setProblem] = useState<{ words: (locale: Locale) => string } | null>(null);
  if (!editable) return <span data-testid="source-access-mode">{accessModeLabel(locale, current)}</span>;
  const save = async () => {
    setSaving(true);
    setProblem(null);
    try {
      const described = await connectorsApi.setAccessMode(workspaceId, connector.connector_key, chosen);
      onChanged?.(described);
    } catch (err) {
      setProblem({ words: (shown) => requestErrorText(shown, err) });
    } finally {
      setSaving(false);
    }
  };
  return (
    <div className="admin-panel__stack admin-panel__stack--compact">
      <div className="admin-users__row-actions" style={{ alignItems: "center" }}>
        <select className="admin-panel__input" style={{ width: "auto" }} aria-label={text(locale, "Access mode", "Zugriffsart")} value={chosen}
          disabled={saving} data-testid="source-access-mode" onChange={(event) => setChosen(event.target.value as AccessMode)}>
          {ACCESS_MODES.map((mode) => <option key={mode} value={mode}>{accessModeLabel(locale, mode)}</option>)}
        </select>
        {chosen !== current ? (
          <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={saving} data-testid="source-access-mode-save"
            onClick={() => void save()}>{saving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save", "Speichern")}</button>
        ) : null}
      </div>
      {chosen === "read_write" ? (
        <span className="admin-panel__muted">
          {text(locale, "Agents may push, create branches and open pull requests on it through the connection.",
            "Agenten dürfen über die Verbindung pushen, Branches anlegen und Pull Requests öffnen.")}
        </span>
      ) : null}
      {problem ? <span className="admin-panel__hint" role="alert" style={{ margin: 0 }}>{problem.words(locale)}</span> : null}
    </div>
  );
}
