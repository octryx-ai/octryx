import { providerModel } from "../providers/models";
import type { AdminConnector } from "../../features/governance/adminPanelTypes.usersProviders";
import type { ConnectorPolicyDraft } from "./useAdminConnectorManagement.types";

// The JSON body of the admin connector save (PUT /admin/chat/api/panel/connectors/{tool}), built from the draft.
// An empty field is left out; a blank secret field therefore keeps the stored secret. A provider pack with a
// guided setup writes the fields it owns; the other fields keep the generic handling below.

const JSON_CONFIG_FIELDS = new Set([
  "knowledge_import_scope",
  "knowledge_import_limits",
  "knowledge_import_retention",
]);

const BOOLEAN_CONFIG_FIELDS = new Set([
  "k8s_use_kubectl",
  "k8s_verify_tls",
  "knowledge_import_enabled",
]);

function isJsonConfigField(field: string) {
  return (
    field.includes("_allowed_") ||
    field.includes("_repos") ||
    field.includes("_spaces") ||
    field.includes("_pages") ||
    JSON_CONFIG_FIELDS.has(field)
  );
}

function parseBooleanConfigValue(value: unknown) {
  return String(value ?? "")
    .trim()
    .toLowerCase() === "true";
}

export function buildConnectorSaveBody(
  connector: AdminConnector,
  draft: Record<string, string>,
  policyDraft: ConnectorPolicyDraft,
): Record<string, unknown> {
  const body: Record<string, unknown> = { is_active: true };
  const guided = providerModel(connector.tool_name)?.save;
  if (guided) Object.assign(body, guided.fields(connector, draft));
  const owned = guided?.owned() ?? [];
  const genericFields = owned === "all" ? [] : connector.fields.filter((field) => !owned.includes(field));
  for (const field of genericFields) {
    const val = draft[field];
    if (val === undefined || val === "") continue;
    if (BOOLEAN_CONFIG_FIELDS.has(field)) {
      body[field] = parseBooleanConfigValue(val);
      continue;
    }
    if (isJsonConfigField(field)) {
      try {
        body[field] = JSON.parse(val);
        continue;
      } catch {
        // Keep as string if JSON parse fails.
      }
    }
    body[field] = val;
  }
  body.tool_policy = {
    tool_instructions: policyDraft.tool_instructions,
    extra_tools: policyDraft.extra_tools,
    disabled_tools: policyDraft.disabled_tools,
  };
  body.policy_active = true;
  return body;
}
