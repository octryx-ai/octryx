import { useCallback, useEffect, useState } from "react";

import { IntegrationCallbackSettings } from "./IntegrationCallbackSettings";
import {
  createCallbackSecret,
  createIntegration,
  deleteIntegration,
  issueIntegrationKey,
  loadIntegrations,
  revokeIntegrationKey,
  rotateIntegrationKey,
  saveIntegrationScopes,
  saveIntegrationSettings,
  type IntegrationSettings,
} from "./workspaceIntegrationsApi";
import {
  keyState,
  readCallbackSecret,
  readIntegrations,
  readIssuedKey,
  toggledScope,
  type Integration,
  type IntegrationsAnswer,
  type IssuedKey,
} from "./workspaceIntegrationsModel";

const errorText = (error: unknown, fallback: string) => (error instanceof Error && error.message ? error.message : fallback);

// The Workspace's integrations as the server lists them; `run` makes one change and reads the list again.
function useWorkspaceIntegrations(workspaceId: string) {
  const [answer, setAnswer] = useState<IntegrationsAnswer | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [issued, setIssued] = useState<IssuedKey | null>(null);
  const [busy, setBusy] = useState(false);

  const reload = useCallback(async () => {
    try {
      const read = readIntegrations(await loadIntegrations(workspaceId));
      setAnswer(read);
      setProblem(read ? null : "The server's answer was not a list of integrations.");
    } catch (error) {
      setAnswer(null);
      setProblem(errorText(error, "The integrations could not be loaded."));
    }
  }, [workspaceId]);

  useEffect(() => {
    setAnswer(null);
    setIssued(null);
    void reload();
  }, [reload]);

  const run = async (action: () => Promise<unknown>, onDone?: (payload: unknown) => void) => {
    setBusy(true);
    try {
      const payload = await action();
      onDone?.(payload);
      await reload();
    } catch (error) {
      setProblem(errorText(error, "The change was not saved."));
    } finally {
      setBusy(false);
    }
  };

  return { answer, problem, issued, setIssued, busy, run };
}

// Workspace → Access → Integrations: another application acting in this Workspace as its own principal. Workspace
// admins and owners manage them; a key's secret is shown once, right after it is issued.
export function WorkspaceIntegrationsSection({ workspaceId }: { workspaceId: string }) {
  const { answer, problem, issued, setIssued, busy, run } = useWorkspaceIntegrations(workspaceId);

  return (
    <section className="admin-panel__card" aria-label="Integrations" data-testid="workspace-integrations">
      <div className="admin-panel__section-header"><span>Integrations</span></div>
      <p className="admin-panel__hint">
        Another application calls Octryx with an integration's key. It acts as its own member of this Workspace, only
        here, and only within the scopes you give it.
      </p>
      {problem ? <p className="sk-err" role="alert">{problem}</p> : null}
      {issued ? <IssuedKeyNotice issued={issued} onDismiss={() => setIssued(null)} /> : null}
      {answer ? (
        <>
          {answer.items.length === 0 ? <p className="admin-panel__hint">No integrations yet.</p> : null}
          {answer.items.map((integration) => (
            <IntegrationCard key={integration.id} integration={integration} scopes={answer.scopes} busy={busy}
              onScopes={(scopes) => void run(() => saveIntegrationScopes(workspaceId, integration.id, scopes))}
              onDelete={() => void run(() => deleteIntegration(workspaceId, integration.id))}
              onIssue={(name) => void run(() => issueIntegrationKey(workspaceId, integration.id, name),
                (payload) => setIssued(readIssuedKey(integration.id, payload)))}
              onRotate={(keyId) => void run(() => rotateIntegrationKey(workspaceId, integration.id, keyId),
                (payload) => setIssued(readIssuedKey(integration.id, payload)))}
              onRevoke={(keyId) => void run(() => revokeIntegrationKey(workspaceId, integration.id, keyId))}
              onSettings={(settings) => void run(() => saveIntegrationSettings(workspaceId, integration.id, settings))}
              onNewSecret={() => void run(() => createCallbackSecret(workspaceId, integration.id),
                (payload) => setIssued(readCallbackSecret(integration.id, payload)))} />
          ))}
          <NewIntegrationForm scopes={answer.scopes} busy={busy}
            onCreate={(name, scopes) => void run(() => createIntegration(workspaceId, name, scopes))} />
        </>
      ) : null}
    </section>
  );
}

function IssuedKeyNotice({ issued, onDismiss }: { issued: IssuedKey; onDismiss: () => void }) {
  return (
    <div className="admin-panel__success" role="status" data-testid="integration-issued-key">
      <p>Copy the {issued.name === "callback secret" ? "callback secret" : `key “${issued.name}”`} now; it is not shown again.</p>
      <code>{issued.secret}</code>
      <button type="button" className="admin-panel__action-btn" onClick={onDismiss}>Done</button>
    </div>
  );
}

function ScopeChecks({ scopes, chosen, disabled, onToggle }: {
  scopes: string[]; chosen: string[]; disabled: boolean; onToggle: (scope: string) => void;
}) {
  return (
    <div className="admin-panel__field">
      {scopes.map((scope) => (
        <label key={scope} className="admin-panel__checkbox">
          <input type="checkbox" checked={chosen.includes(scope)} disabled={disabled} onChange={() => onToggle(scope)} />
          {scope}
        </label>
      ))}
    </div>
  );
}

type CardProps = {
  integration: Integration;
  scopes: string[];
  busy: boolean;
  onScopes: (scopes: string[]) => void;
  onDelete: () => void;
  onIssue: (name: string) => void;
  onRotate: (keyId: string) => void;
  onRevoke: (keyId: string) => void;
  onSettings: (settings: IntegrationSettings) => void;
  onNewSecret: () => void;
};

function IntegrationCard(props: CardProps) {
  const { integration, scopes, busy, onScopes, onDelete, onIssue, onRotate, onRevoke, onSettings, onNewSecret } = props;
  const [keyName, setKeyName] = useState("");
  return (
    <div className="admin-modal__stack" data-testid="integration-card">
      <div className="admin-panel__section-header">
        <span>{integration.name}</span>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger" disabled={busy}
          onClick={onDelete}>Delete integration</button>
      </div>
      <ScopeChecks scopes={scopes} chosen={integration.scopes} disabled={busy}
        onToggle={(scope) => onScopes(toggledScope(integration.scopes, scope))} />
      <div className="admin-panel__table-wrap">
        <table className="admin-panel__table">
          <thead><tr><th>Key</th><th>Starts with</th><th>Last used</th><th>State</th><th /></tr></thead>
          <tbody>
            {integration.keys.map((key) => (
              <tr key={key.id}>
                <td>{key.name}</td>
                <td><code>{key.prefix}</code></td>
                <td>{key.lastUsedAt ?? "never"}</td>
                <td>{keyState(key)}</td>
                <td>
                  {keyState(key) === "active" ? (
                    <>
                      <button type="button" className="admin-panel__action-btn" disabled={busy}
                        onClick={() => onRotate(key.id)}>Rotate</button>
                      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--danger"
                        disabled={busy} onClick={() => onRevoke(key.id)}>Revoke</button>
                    </>
                  ) : null}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      <label className="admin-panel__field">
        New key name
        <input className="admin-panel__input" value={keyName} onChange={(event) => setKeyName(event.target.value)} />
      </label>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={busy || !keyName.trim()} onClick={() => { onIssue(keyName.trim()); setKeyName(""); }}>Issue key</button>
      <IntegrationCallbackSettings integration={integration} busy={busy} onSave={onSettings} onNewSecret={onNewSecret} />
    </div>
  );
}

function NewIntegrationForm({ scopes, busy, onCreate }: {
  scopes: string[]; busy: boolean; onCreate: (name: string, scopes: string[]) => void;
}) {
  const [name, setName] = useState("");
  const [chosen, setChosen] = useState<string[]>([]);
  return (
    <div className="admin-modal__stack" data-testid="integration-new">
      <div className="admin-panel__section-header"><span>New integration</span></div>
      <label className="admin-panel__field">
        Name
        <input className="admin-panel__input" value={name} onChange={(event) => setName(event.target.value)} />
      </label>
      <ScopeChecks scopes={scopes} chosen={chosen} disabled={busy} onToggle={(scope) => setChosen(toggledScope(chosen, scope))} />
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={busy || !name.trim()}
        onClick={() => { onCreate(name.trim(), chosen); setName(""); setChosen([]); }}>Create integration</button>
    </div>
  );
}
