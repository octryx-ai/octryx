import type { FormState } from "../../../features/workspaceKnowledge/connectorFormTypes";
export type { FormState, RecordTable } from "../../../features/workspaceKnowledge/connectorFormTypes";
import { splitProducts } from "../../../features/workspaceKnowledge/workspaceKnowledgeRequest";
import { DEFAULT_SCHEDULE_INTERVAL_MINUTES, MAX_SCHEDULE_INTERVAL_MINUTES, MIN_SCHEDULE_INTERVAL_MINUTES } from "../../../features/workspaceKnowledge/connectorTypes";
import { scheduleOf } from "../../../features/workspaceKnowledge/connectorConfig";
import type { ConnectorConfig, ConnectorKind, SourceConnector } from "../../../features/workspaceKnowledge/connectorTypes";
import { EMPTY_GIT_FIELDS } from "../../../features/workspaceKnowledge/gitRepositoryScope";
import { providerKnowledge } from "../../../features/providers/installedKnowledge";
import { emptyRestKnowledgeForm } from "../../../features/workspaceKnowledge/rest/restSourceForm";

// The kinds this form configures, in selector order.
export const CONNECTOR_KINDS: ConnectorKind[] = [...providerKnowledge]
  .sort((a, b) => (a.position ?? 0) - (b.position ?? 0)).map((item) => item.kind);

const CONNECTOR_KEY = /^[a-z0-9][a-z0-9-]{0,39}$/;
const PRODUCT = /^[a-z0-9][a-z0-9-]{0,39}$/;
const VERSION = /^[0-9A-Za-z][0-9A-Za-z._+-]{0,39}$/;
const CONNECTION_ID = /^[A-Za-z0-9_-]{1,36}$/;
/** Whether a connector of this kind can be pinned to one named connection by id. */
export function pinnable(kind: ConnectorKind): boolean {
  return providerKnowledge.some((item) => item.kind === kind && item.pinnable !== false);
}
// The schedule offered as presets; any other stored interval stays editable as "custom".
export const SCHEDULE_PRESETS: { minutes: number; label: string }[] = [
  { minutes: 15, label: "Every 15 minutes" },
  { minutes: 60, label: "Every hour" },
  { minutes: 360, label: "Every 6 hours" },
  { minutes: 1440, label: "Daily" },
];

/** The preset matching an interval text, or "custom" for any other value (kept as typed, never rounded). */
export function schedulePresetOf(interval: string): string {
  const minutes = Number(interval);
  return SCHEDULE_PRESETS.some((preset) => preset.minutes === minutes) ? String(minutes) : "custom";
}

/** The space key inside a pasted source address, or null. Only used to explain a refusal, never to rewrite. */
export function spaceKeyFromUrl(value: string): string | null {
  return providerKnowledge.find((item) => item.spaceKey)?.spaceKey?.(value) ?? null;
}

export function initialForm(connector: SourceConnector | null): FormState {
  const empty: FormState = {
    key: "", kind: CONNECTOR_KINDS[0] ?? "", keys: "", scopeMode: "spaces", pageTrees: [], jql: "", knowledgeBases: "", tables: [], articleQuery: "", recordQuery: "",
    products: "", version: "", limit: "100", state: "active",
    scheduleEnabled: false, scheduleInterval: String(DEFAULT_SCHEDULE_INTERVAL_MINUTES), releases: null,
    connectionId: "", cluster: "", namespaces: "", rest: emptyRestKnowledgeForm(), ...EMPTY_GIT_FIELDS,
  };
  if (!connector) return empty;
  const { scope } = connector;
  const schedule = scheduleOf(connector);
  const kind = CONNECTOR_KINDS.find((item) => item === connector.kind);
  if (!kind) throw new Error("This source provider is not installed.");
  return {
    ...empty,
    key: connector.connector_key,
    kind,
    products: connector.products.join(", "),
    version: connector.version ?? "",
    limit: String(connector.max_items_per_run),
    state: connector.state,
    scheduleEnabled: schedule.enabled,
    scheduleInterval: String(schedule.interval_minutes),
    connectionId: typeof scope.connection_id === "string" ? scope.connection_id : "",
    ...providerKnowledge.find((item) => item.kind === kind)?.initial(scope, connector),
  };
}

// Switching the kind of a new connector clears every kind-specific scope field.
export function resetScope(kind: ConnectorKind): Partial<FormState> {
  return { kind, keys: "", scopeMode: "spaces", pageTrees: [], jql: "", knowledgeBases: "", tables: [], articleQuery: "", recordQuery: "", connectionId: "", cluster: "", namespaces: "", rest: emptyRestKnowledgeForm(), ...EMPTY_GIT_FIELDS };
}

export function validate(form: FormState): { config: ConnectorConfig } | { problem: string } {
  if (!CONNECTOR_KEY.test(form.key)) return { problem: "The name must be a short slug: lowercase letters, digits and dashes." };
  const scoped = providerKnowledge.find((item) => item.kind === form.kind)?.validate(form)
    ?? { problem: "This source provider is not installed." };
  if ("problem" in scoped) return scoped;
  const products = splitProducts(form.products);
  if (products.length > 8 || products.some((product) => !PRODUCT.test(product))) {
    return { problem: "Products are up to 8 lowercase slugs, for example spring-boot." };
  }
  const version = form.version.trim() || null;
  if (version && (!products.length || !VERSION.test(version))) {
    return { problem: "A version needs a product, and is a short version label such as 3.2 or 2024.1." };
  }
  const connectionId = form.connectionId.trim();
  if (connectionId && !CONNECTION_ID.test(connectionId)) {
    return { problem: "The connection id is the id shown on the connection (letters, digits, '-' or '_'), or default." };
  }
  const limit = Number(form.limit);
  if (!Number.isInteger(limit) || limit < 1 || limit > 500) return { problem: "Items per run is a whole number from 1 to 500." };
  const interval = Number(form.scheduleInterval);
  if (!Number.isInteger(interval) || interval < MIN_SCHEDULE_INTERVAL_MINUTES || interval > MAX_SCHEDULE_INTERVAL_MINUTES) {
    return {
      problem: `The schedule interval is a whole number of minutes from ${MIN_SCHEDULE_INTERVAL_MINUTES} to `
        + `${MAX_SCHEDULE_INTERVAL_MINUTES} (7 days).`,
    };
  }
  return {
    config: {
      ...scoped.scope,
      kind: form.kind,
      products,
      version,
      max_items_per_run: limit,
      state: form.state,
      schedule_enabled: form.scheduleEnabled,
      schedule_interval_minutes: interval,
      // Also replaced by every save: an omitted pin would unpin the connector.
      ...(pinnable(form.kind) ? { connection_id: connectionId || null } : {}),
    },
  };
}
