import { useState } from "react";
import { connectorsApi } from "../../../../features/workspaceKnowledge/connectorsApi";
import type { SourceConnector } from "../../../../features/workspaceKnowledge/connectorTypes";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { requestErrorText } from "./sourceErrorText";
import { SourceTime } from "./SourceTime";

type SourceGitTokenProps = {
  connector: SourceConnector; workspaceId: string; editable: boolean; onChanged?: (connector: SourceConnector) => void;
};

/** Entering, replacing and removing the token; the typed token is dropped once it is saved or cancelled. */
function useGitTokenEditor({ connector, workspaceId, onChanged }: Omit<SourceGitTokenProps, "editable">) {
  const [entering, setEntering] = useState(false);
  const [token, setToken] = useState("");
  const [saving, setSaving] = useState(false);
  // Worded when shown, so an open problem follows a change of language.
  const [problem, setProblem] = useState<{ words: (locale: Locale) => string } | null>(null);

  const act = async (request: () => Promise<SourceConnector>) => {
    setSaving(true);
    setProblem(null);
    try {
      const described = await request();
      setEntering(false);
      setToken("");
      onChanged?.(described);
    } catch (err) {
      setProblem({ words: (current) => requestErrorText(current, err) });
    } finally {
      setSaving(false);
    }
  };
  const replace = () => {
    if (!token.trim()) {
      setProblem({ words: (current) => text(current, "Enter the Git access token.", "Git-Zugriffstoken eingeben.") });
      return;
    }
    void act(() => connectorsApi.replaceGitToken(workspaceId, connector.connector_key, token.trim()));
  };
  const remove = () => void act(() => connectorsApi.removeGitToken(workspaceId, connector.connector_key));
  const start = () => { setEntering(true); setProblem(null); };
  const cancel = () => { setEntering(false); setToken(""); setProblem(null); };

  return { entering, token, setToken, saving, problem, replace, remove, start, cancel };
}

// A Bitbucket Data Center repository's own Git token (Data Center answers 500 on Git over HTTPS for
// the connection's OpenID Connect token). The panel shows only whether one is configured; an author replaces it (the
// server checks it against this repository first) or removes it (Git then signs in with the connection again).
export function SourceGitToken({ connector, workspaceId, editable, onChanged }: SourceGitTokenProps) {
  const locale = useLocale();
  const state = connector.git_token ?? { configured: false };
  const { entering, token, setToken, saving, problem, replace, remove, start, cancel } =
    useGitTokenEditor({ connector, workspaceId, onChanged });

  return (
    <div className="admin-panel__stack admin-panel__stack--compact" data-testid="source-git-token">
      <div className="admin-users__row-actions" style={{ alignItems: "center", flexWrap: "wrap" }}>
        <span data-testid="source-git-token-state">
          {state.configured ? text(locale, "Git token configured", "Git-Token konfiguriert")
            : text(locale, "No Git token: Git signs in with the connection", "Kein Git-Token: Git meldet sich über die Verbindung an")}
          {state.configured && state.set_at ? <span className="admin-panel__muted"> · {text(locale, "set", "gesetzt")} <SourceTime value={state.set_at} /></span> : null}
        </span>
        {editable && !entering ? (
          <>
            <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={saving} data-testid="source-git-token-replace"
              onClick={start}>
              {state.configured ? text(locale, "Replace", "Ersetzen") : text(locale, "Set", "Setzen")}
            </button>
            {state.configured ? (
              <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={saving} data-testid="source-git-token-remove"
                onClick={remove}>{saving ? text(locale, "Removing…", "Wird entfernt…") : text(locale, "Remove", "Entfernen")}</button>
            ) : null}
          </>
        ) : null}
      </div>
      {editable && entering ? (
        <div className="admin-users__row-actions" style={{ alignItems: "center", flexWrap: "wrap" }}>
          <input className="admin-panel__input" type="password" autoComplete="new-password" aria-label={text(locale, "Git access token", "Git-Zugriffstoken")}
            placeholder={text(locale, "Bitbucket HTTP access token (Repository write)", "Bitbucket-HTTP-Zugriffstoken (Repository write)")}
            value={token} disabled={saving}
            data-testid="source-git-token-input" onChange={(event) => setToken(event.target.value)} />
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary knowledge-source__action" disabled={saving}
            data-testid="source-git-token-save" onClick={replace}>{saving ? text(locale, "Checking…", "Wird geprüft…") : text(locale, "Save", "Speichern")}</button>
          <button type="button" className="admin-panel__action-btn knowledge-source__action" disabled={saving}
            onClick={cancel}>{text(locale, "Cancel", "Abbrechen")}</button>
        </div>
      ) : null}
      {problem ? <span className="admin-panel__hint" role="alert" style={{ margin: 0 }}>{problem.words(locale)}</span> : null}
    </div>
  );
}
