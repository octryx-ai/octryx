import { text, useLocale } from "../../../i18n/index";
import { connectorDescription } from "./connectorCatalog";
import { useState } from "react";

import { ConfiguredConnectorActions } from "./ConfiguredConnectorActions";
import { ConfiguredConnectorFieldsPanel } from "./ConfiguredConnectorFieldsPanel";
import { ConfiguredConnectorHeader } from "./ConfiguredConnectorHeader";
import { ConfiguredConnectorHealthTools } from "./ConfiguredConnectorHealthTools";
import { ConfiguredConnectorToolList } from "./ConfiguredConnectorToolList";
import { providerModel } from "../../providers/models";
import { providerUi } from "../../providers/uis";
import { NamedConnections } from "../namedConnections/NamedConnections";
import { namedConnector } from "../namedConnections/namedConnectionsParse";
import { useNamedDescriptors } from "../namedConnections/useNamedDescriptors";
import { SecretRebindPanel } from "../../secretRebind/SecretRebindPanel";
import { useConnectorSecretRebind } from "../../secretRebind/useConnectorSecretRebind";

type ConfiguredConnectorCardProps = {
  connector: any;
  ctx: Record<string, unknown>;
  // Rendered inside the connector drawer (no card header; the grid card opens the drawer).
  inDrawer?: boolean;
};

export function ConfiguredConnectorCard({
  connector,
  ctx,
  inDrawer = false,
}: ConfiguredConnectorCardProps) {
  const {
    CONNECTOR_COLORS,
    expandedConnector,
    getConnectorDraft,
    handleSaveConnector,
    readJson,
  } = ctx as Record<string, any>;

  const isOpen = expandedConnector === connector.tool_name;
  const draft = getConnectorDraft(connector.tool_name);
  const health = connector.health ?? null;
  const iconColor = CONNECTOR_COLORS[connector.tool_name] || "#666";
  const rebind = useConnectorSecretRebind(connector, draft, handleSaveConnector);
  // Every connector type with a server descriptor may hold several global accounts beside this one (the
  // "default"); the registry says which, so this card names no connector type.
  const named = namedConnector(connector.tool_name, useNamedDescriptors(readJson));
  // A provider pack may bring a guided form: a save with draft errors is stopped and every error is shown inline.
  const setup = providerModel(connector.tool_name)?.setup;
  const view = setup ? setup.view(connector, draft) : null;
  const guidedErrors = setup ? setup.hasErrors(view) : false;
  const [saveAttempted, setSaveAttempted] = useState(false);
  const save = () => {
    if (guidedErrors) {
      setSaveAttempted(true);
      return;
    }
    void rebind.save();
  };

  const body = (
    <ConnectorCardBody connector={connector} ctx={ctx} inDrawer={inDrawer} draft={draft} view={view} rebind={rebind}
      saveAttempted={saveAttempted} onSave={save} guidedErrors={guidedErrors} named={named} />
  );
  if (inDrawer) return body;

  return (
    <div
      className={`connector-card ${isOpen ? "connector-card--open" : ""} ${connector.configured ? "connector-card--configured" : ""}`}
    >
      <ConfiguredConnectorHeader
        connector={connector}
        health={health}
        iconColor={iconColor}
        isOpen={isOpen}
        ctx={ctx}
      />
      {isOpen && body}
    </div>
  );
}

type BodyProps = {
  connector: any;
  ctx: Record<string, unknown>;
  inDrawer: boolean;
  draft: any;
  view: any;
  rebind: ReturnType<typeof useConnectorSecretRebind>;
  saveAttempted: boolean;
  onSave: () => void;
  guidedErrors: boolean;
  named: ReturnType<typeof namedConnector>;
};

function ConnectorCardBody({ connector, ctx, inDrawer, draft, view, rebind, saveAttempted, onSave, guidedErrors, named }: BodyProps) {
  const ctxValues = ctx as Record<string, any>;
  const locale = useLocale();
  const guided = Boolean(view);
  const ConnectorPanel = providerUi(connector.tool_name)?.ConnectorPanel;
  return (
    <div className="connector-card__body">
      {/* In the side panel the connector's description is not repeated: the Connector settings help has it. */}
      {inDrawer ? null : <p className="connector-card__description">{connectorDescription(connector.description, locale)}</p>}
      <GuidedOrPlainFields connector={connector} draft={draft} view={view} ctx={ctx} rebind={rebind} showAllErrors={saveAttempted} />
      {rebind.flow ? (
        <SecretRebindPanel
          flow={rebind.flow}
          busy={ctxValues.connectorSaving === connector.tool_name}
          onReenter={rebind.chooseReenter}
          onConfirmStep={() => void rebind.chooseConfirm()}
          onConfirm={() => void rebind.confirm()}
          onBack={() => void rebind.backToChoice()}
        />
      ) : null}
      <ConfiguredConnectorActions
        connector={connector}
        testResult={ctxValues.connectorTestResult[connector.tool_name]}
        ctx={ctx}
        onSave={onSave}
        saveBlockedMessage={
          guided && saveAttempted && guidedErrors
            ? text(locale, "Not saved: fix the highlighted fields.", "Nicht gespeichert. Bitte die markierten Felder korrigieren.")
            : null
        }
        testLabel={guided ? text(locale, "Test saved connection", "Gespeicherte Verbindung testen") : undefined}
        testNote={providerModel(connector.tool_name)?.setup?.testNote(locale)}
      />
      {named && ctxValues.readJson ? (
        <NamedConnections
          projectId={null}
          connector={named.connector}
          label={connector.label || connector.tool_name}
          readJson={ctxValues.readJson}
        />
      ) : null}
      {ConnectorPanel ? <ConnectorPanel connector={connector} ctx={ctx} /> : null}
      <ConfiguredConnectorHealthTools
        connector={connector}
        healthHistory={ctxValues.connectorHealthHistory[connector.tool_name] || []}
        ctx={ctx}
      />
      <ConfiguredConnectorToolList tools={connector.tools || []} />
    </div>
  );
}

function GuidedOrPlainFields({
  connector,
  draft,
  view,
  ctx,
  rebind,
  showAllErrors,
}: Pick<BodyProps, "connector" | "draft" | "view" | "ctx" | "rebind"> & { showAllErrors: boolean }) {
  const SetupFields = providerUi(connector.tool_name)?.SetupFields;
  return view && SetupFields ? (
    <SetupFields
      connector={connector}
      draft={draft}
      view={view}
      ctx={ctx}
      rebind={rebind}
      showAllErrors={showAllErrors}
    />
  ) : (
    <ConfiguredConnectorFieldsPanel
      connector={connector}
      draft={draft}
      ctx={ctx}
      rebind={rebind}
    />
  );
}
