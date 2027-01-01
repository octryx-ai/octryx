import { providerKnowledge } from "../providers/installedKnowledge";
import { DEFAULT_SCHEDULE_INTERVAL_MINUTES, type AccessMode, type ConnectorConfig, type ConnectorSchedule, type SourceConnector } from "./connectorTypes";

/** The access mode of a Git repository read through a connection; null for any other source. */
export function accessModeOf(connector: SourceConnector): AccessMode | null {
  if (connector.kind !== "git_repository") return null;
  const mode = connector.access_mode ?? connector.scope?.access_mode ?? null;
  return mode === "read_only" || mode === "read_write" ? mode : null;
}

/** Whether a source can carry its own Git token: a Bitbucket Data Center repository read through a connection. */
export function takesGitToken(connector: SourceConnector): boolean {
  return connector.kind === "git_repository" && connector.scope?.host === "bitbucket_datacenter"
    && repositoryConnectionOf(connector) !== null;
}

/** The connection a Git repository is read with; null for a public repository or any other source. */
export function repositoryConnectionOf(connector: SourceConnector): string | null {
  if (connector.kind !== "git_repository") return null;
  const id = connector.connection_id ?? connector.scope?.connection_id ?? null;
  return typeof id === "string" && id ? id : null;
}

export function scheduleOf(connector: SourceConnector): ConnectorSchedule {
  return connector.schedule ?? { enabled: false, interval_minutes: DEFAULT_SCHEDULE_INTERVAL_MINUTES, next_run_at: null };
}

// The stored configuration of a listed connector, for a pause/resume toggle. It carries the schedule unchanged,
// so pausing or resuming never switches a schedule off.
export function configOf(connector: SourceConnector, state = connector.state): ConnectorConfig {
  const schedule = scheduleOf(connector);
  const base = {
    products: connector.products,
    version: connector.version,
    max_items_per_run: connector.max_items_per_run,
    state,
    schedule_enabled: schedule.enabled,
    schedule_interval_minutes: schedule.interval_minutes,
  };
  const { scope } = connector;
  const pin = typeof scope.connection_id === "string" && scope.connection_id ? { connection_id: scope.connection_id } : {};
  const provider = providerKnowledge.find((entry) => entry.kind === connector.kind);
  if (!provider) throw new Error("This source provider is not installed.");
  return { ...base, ...(provider.pinnable === false ? {} : pin), ...provider.stored(scope, connector), kind: provider.kind };
}
