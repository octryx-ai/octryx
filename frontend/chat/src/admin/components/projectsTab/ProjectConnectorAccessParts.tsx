// Workspace › Data › Connectors: the parts of a connector's access panel (limits and own connections).
import { FormSection } from "../../../layout/FormSection";
import { NamedConnections } from "../namedConnections/NamedConnections";
import { providerUis } from "../../providers/installedUi";
import { WorkspaceConnectorConnection } from "./WorkspaceConnectorConnection";
import type { connectionProduct } from "./workspaceConnectionModel";
import { limitKey, unsupportedLimit } from "./projectConnectorLimitCodec";
import { labelForLimitField } from "./ProjectConnectorSettingsHelpers";
import type { ConnectorDraft, ProjectConnectorAccess } from "./ProjectConnectorSettingsHelpers";

type ReadJson = <T = unknown>(url: string, init?: RequestInit) => Promise<T>;

// Limits without their own input: one text area each, labelled from the field name.
function GenericLimitFields({ fields, draft, update }: { fields: string[]; draft: ConnectorDraft; update: (patch: Partial<ConnectorDraft>) => void }) {
  return (
    <>
      {fields.map((fieldName) => (
        <label className="admin-form-field" key={fieldName}>
          <span className="admin-form-field__label">{labelForLimitField(fieldName)}</span>
          <textarea
            className="admin-panel__input"
            rows={3}
            disabled={unsupportedLimit(fieldName, draft.storedLimits?.[fieldName])}
            value={unsupportedLimit(fieldName, draft.storedLimits?.[fieldName])
              ? "This limit needs its provider to be edited." : draft.genericLimits[fieldName] || ""}
            onChange={(event) => update({ genericLimits: { ...draft.genericLimits, [fieldName]: event.target.value } })}
            placeholder="Empty: the platform's values apply"
          />
        </label>
      ))}
    </>
  );
}

// "Workspace limits": the known limit fields with their own inputs, any other limit as plain text.
export function ConnectorAccessLimits({ connector, projectId, readJson, draft, update }: {
  connector: ProjectConnectorAccess;
  projectId: string;
  readJson: ReadJson;
  draft: ConnectorDraft;
  update: (patch: Partial<ConnectorDraft>) => void;
}) {
  const limitFields = connector.limit_fields || [];
  const genericFields = limitFields.filter((fieldName) => !limitKey(fieldName));
  if (!limitFields.length) return null;
  const position = (keys: readonly string[] = []) => limitFields.findIndex((field) => keys.includes(field));
  const panels = providerUis.filter((ui) => position(ui.limitKeys) >= 0)
    .sort((a, b) => position(a.limitKeys) - position(b.limitKeys));
  return (
    <FormSection title="Workspace limits">
      {panels.map(({ key, LimitFields }) => (LimitFields ? (
        <LimitFields key={key} connector={connector} projectId={projectId} readJson={readJson} draft={draft} update={update} />
      ) : null))}
      <GenericLimitFields fields={genericFields} draft={draft} update={update} />
    </FormSection>
  );
}

// This Workspace's own connection (products with one) and its named connections.
export function ConnectorOwnConnections({ connector, projectId, readJson, product, named, markOwnReady }: {
  connector: ProjectConnectorAccess;
  projectId: string;
  readJson: ReadJson;
  product: ReturnType<typeof connectionProduct>;
  named: boolean;
  markOwnReady: (connectorName: string, ready: boolean) => void;
}) {
  const name = connector.connector_name;
  return (
    <>
      {product ? (
        <WorkspaceConnectorConnection
          projectId={projectId}
          connectorName={name}
          product={product}
          label={connector.label}
          readJson={readJson}
          onReadyChange={(ready) => markOwnReady(name, ready)}
        />
      ) : null}

      {named ? (
        <NamedConnections
          projectId={projectId}
          connector={name}
          label={connector.label}
          readJson={readJson}
          onReadyChange={(ready) => markOwnReady(name, ready)}
        />
      ) : null}
    </>
  );
}
