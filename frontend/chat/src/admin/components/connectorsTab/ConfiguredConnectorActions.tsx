import { text, useLocale } from "../../../i18n/index";
import { PanelFooterActions } from "../../../layout/PanelFooterSlot";
import { testResultHint } from "./oidcClientCredentialsModel";
import { providerModels } from "../../providers/installedModels";
import { ConnectorScopeCheck } from "../connectorTest/ConnectorScopeCheck";
import { scopeCheckOf } from "../connectorTest/scopeCheckModel";

type ConfiguredConnectorActionsProps = {
  connector: any;
  testResult: any;
  ctx: Record<string, unknown>;
  onSave: () => void;
  // Optional, per connector (source): why a save was stopped, and a precise test label and scope note.
  saveBlockedMessage?: string | null;
  testLabel?: string;
  testNote?: string;
};

type ConnectorTestOutcome = {
  ok?: boolean;
  scope_warning?: unknown;
  summary?: string;
  details?: string | null;
};

// The answer of the last connection test: its summary, each endpoint, the visible scope and a hint.
function ConnectorTestResult({ testResult }: { testResult: ConnectorTestOutcome }) {
  const scopeCheck = scopeCheckOf(testResult);
  const endpoints = providerModels.flatMap((model) => model.testEndpoints?.(testResult) ?? []);
  const tone = !testResult.ok ? "fail" : testResult.scope_warning ? "warn" : "ok";
  return (
    <div
      className={`connector-card__test-result connector-card__test-result--${tone}`}
      data-testid="connector-test-result" role="status"
    >
      <strong>{tone === "ok" ? "✓" : tone === "warn" ? "⚠" : "✗"}</strong> {testResult.summary}
      {testResult.details ? (
        <div className="connector-card__test-details">
          {testResult.details}
        </div>
      ) : null}
      {/* A coded failure (token endpoint, client, target system) in plain words. */}
      {/* A Scripted REST test reports each endpoint on its own line. */}
      {endpoints.length ? (
        <ul className="connector-card__test-details" data-testid="connector-test-endpoints">
          {endpoints.map((line) => (
            <li key={line.endpoint} data-ok={line.ok ? "yes" : "no"}>
              <strong>{line.ok ? "✓" : "✗"} {line.label}</strong>: {line.text}
            </li>
          ))}
        </ul>
      ) : null}
      {/* Delivery 5: configured versus visible spaces/projects/tables of the tested account. */}
      {scopeCheck ? <ConnectorScopeCheck check={scopeCheck} /> : null}
      {testResultHint(testResult) ? (
        <div className="connector-card__test-details" data-testid="connector-test-hint">
          {testResultHint(testResult)}
        </div>
      ) : null}
    </div>
  );
}

type ConnectorActionButtonsProps = {
  supportsTest: boolean;
  configured: boolean;
  testing: boolean;
  saving: boolean;
  testLabel: string;
  testNote?: string;
  onTest: () => void;
  onSave: () => void;
};

// Test (when the connector supports it) and Save, the primary action last.
function ConnectorActionButtons({
  supportsTest,
  configured,
  testing,
  saving,
  testLabel,
  testNote,
  onTest,
  onSave,
}: ConnectorActionButtonsProps) {
  const locale = useLocale();
  return (
    <div className="connector-card__actions">
      {supportsTest ? (
        <button
          type="button"
          className="admin-panel__action-btn"
          disabled={!configured || testing}
          onClick={onTest}
          title={configured ? testNote ?? text(locale, "Test connection", "Verbindung testen") : text(locale, "Save configuration first", "Zuerst Konfiguration speichern")}
          data-testid="connector-test"
        >
          {testing ? text(locale, "Testing…", "Wird getestet…") : testLabel === "Test connection" ? text(locale, testLabel, "Verbindung testen") : testLabel}
        </button>
      ) : null}
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        disabled={saving}
        onClick={onSave}
      >
        {saving ? text(locale, "Saving…", "Wird gespeichert…") : text(locale, "Save", "Speichern")}
      </button>
    </div>
  );
}

export function ConfiguredConnectorActions({
  connector,
  testResult,
  ctx,
  onSave,
  saveBlockedMessage = null,
  testLabel = "Test connection",
  testNote,
}: ConfiguredConnectorActionsProps) {
  const { connectorSaving, connectorTesting, handleTestConnector } =
    ctx as Record<string, any>;

  return (
    <>
      {testResult ? <ConnectorTestResult testResult={testResult} /> : null}

      {/* In the connector's side panel Save and the test sit in the panel footer, bottom right
          (primary last); without a panel they stay in place. What the test checks is in the Connector settings help. */}
      <PanelFooterActions>
        <ConnectorActionButtons
          supportsTest={connector.supports_test}
          configured={connector.configured}
          testing={connectorTesting === connector.tool_name}
          saving={connectorSaving === connector.tool_name}
          testLabel={testLabel}
          testNote={testNote}
          onTest={() => void handleTestConnector(connector.tool_name)}
          onSave={onSave}
        />
      </PanelFooterActions>
      {saveBlockedMessage ? (
        <div className="connector-setup__notes">
          <p className="security-field-hint security-field-hint--error" role="alert">{saveBlockedMessage}</p>
        </div>
      ) : null}
    </>
  );
}
