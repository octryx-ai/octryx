import { reasonText } from "../../../features/workspaceKnowledge/connectorReasons";
import type { RepositorySource } from "../../../features/projectsTab/repositories/workspaceRepositoriesApi";
import { text, type Locale } from "../../../i18n/index";
import { repoText } from "./repositoriesGerman";

export function repositoryDisplayName(path: string): string {
  const parts = path.trim().replace(/\.git$/i, "").split("/").filter(Boolean);
  return parts.slice(-2).join("/") || path;
}

export type RepositoryStateTone = "neutral" | "info" | "problem";

export type RepositoryOverviewRow = {
  kind: "source" | "record"; key: string; id: string; name: string; path: string;
  origin: string; originTitle: string;
  access: string; accessTitle: string;
  status: string; statusTitle: string; tone: RepositoryStateTone;
  canSetUp: boolean;
  branch?: string | null;
  // Read from the Knowledge source, not stored on the record.
  branchFromSource?: boolean;
  setup?: { text: string; missing: boolean } | null;
  recordId?: string | null;
};

const CONNECTION_TYPES: Record<string, string> = {
  bitbucket: "Bitbucket", github: "GitHub", gitlab: "GitLab", azure_devops: "Azure DevOps",
};

export function connectionTypeLabel(type: string): string {
  const known = CONNECTION_TYPES[type];
  if (known) return known;
  const words = type.replaceAll("_", " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : "Connection";
}

export function sourceOrigin(source: RepositorySource | undefined, locale: Locale = "en"): { label: string; title: string } {
  if (!source || !source.fetch_mode) return { label: "Knowledge source", title: "A Knowledge repository source." };
  if (source.fetch_mode === "local_snapshot") {
    return { label: "Snapshot", title: "A checkout a launcher uploaded as a local snapshot (Knowledge › Sources)." };
  }
  if (source.connection) {
    const type = connectionTypeLabel(source.connection.type);
    const name = source.connection.name.trim();
    return { label: name && name !== type ? `${type} · ${name}` : type,
      title: text(locale, `Read through the ${type} connection "${name || type}" (Admin › Connections).`,
        `Wird über die ${type}-Verbindung „${name || type}“ gelesen (Admin › Verbindungen).`) };
  }
  return { label: "Git", title: "A public Git repository, read without a connection." };
}

const ACCESS_LABELS: Record<string, string> = { read_only: "Read only", read_write: "Read and write" };

export function sourceAccess(source: RepositorySource | undefined): { label: string; title: string } {
  const label = source?.access_mode ? ACCESS_LABELS[source.access_mode] : undefined;
  if (label) {
    return { label, title: source?.access_mode === "read_write"
      ? "Agents may create branches, push commits and open pull requests through the connection."
      : "Agents may read the repository but not write to it through the connection." };
  }
  if (source?.fetch_mode === "local_snapshot") return { label: "–", title: "An uploaded snapshot; agents do not reach the repository through it." };
  if (source?.fetch_mode && !source.connection) return { label: "–", title: "Not read through a connection; no access mode applies." };
  return { label: "–", title: "Access mode unknown." };
}

const NO_GIT_ACCESS = new Set(["source_unauthorized", "git_token_invalid", "git_token_wrong_repository"]);
const SYNC_FAILED = new Set(["failed", "needs_configuration"]);
export const EMPTY_REPOSITORY_LABEL = "Empty repository — ready for a first commit";

function failedSync(source: RepositorySource, reason: string, locale: Locale): { label: string; title: string; tone: RepositoryStateTone } {
  const kept = source.commit
    ? text(locale, " The last synced commit stays available.", " Der zuletzt synchronisierte Commit bleibt verfügbar.") : "";
  if (NO_GIT_ACCESS.has(reason)) {
    return { label: "Sync failed: no Git access", tone: "problem",
      title: text(locale,
        `The last sync failed: ${reasonText(reason)}. Set a Git token on the repository (Knowledge › Sources) `
          + `or fix the connection's credential (Admin › Connections), then run the sync again.${kept}`,
        `Die letzte Synchronisierung ist fehlgeschlagen (${reason}). Hinterlegen Sie ein Git-Token für das Repository (Wissen › Quellen) `
          + `oder korrigieren Sie die Zugangsdaten der Verbindung (Admin › Verbindungen) und synchronisieren Sie erneut.${kept}`) };
  }
  return { label: "Sync failed", tone: "problem",
    title: text(locale,
      `The last sync failed${reason ? `: ${reasonText(reason)}` : ""}. Check the source in Knowledge › Sources.${kept}`,
      `Die letzte Synchronisierung ist fehlgeschlagen${reason ? ` (${reason})` : ""}. Prüfen Sie die Quelle unter Wissen › Quellen.${kept}`) };
}

export function sourceStatus(source: RepositorySource, locale: Locale = "en"): { label: string; title: string; tone: RepositoryStateTone } {
  const sync = source.last_sync;
  if (sync && SYNC_FAILED.has(sync.state)) return failedSync(source, sync.reason || "", locale);
  if (sync?.state === "running") {
    return { label: "Syncing", tone: "info", title: "A sync of this Knowledge source is running." };
  }
  if (sync?.state === "completed" && sync.reason === "repository_empty") {
    return { label: EMPTY_REPOSITORY_LABEL, tone: "neutral",
      title: "The repository exists but has no commits yet, so the sync found nothing to read. Push a first commit "
        + "and sync again." };
  }
  if (source.commit) {
    return { label: "Synced", tone: "neutral", title: "Synced and searchable in Knowledge." };
  }
  if (source.fetch_mode === "local_snapshot") {
    return { label: "Waiting for upload", tone: "neutral",
      title: "No snapshot has been uploaded yet; a launcher uploads the checkout." };
  }
  return { label: "Waiting for sync", tone: "neutral", title: sync
    ? "The last sync ended without a commit; the repository can be set up for runs after a sync with a commit."
    : "The Knowledge source has not synced a commit yet; the repository can be set up for runs after the first sync." };
}

export function sourceRows(sources: RepositorySource[], locale: Locale = "en"): RepositoryOverviewRow[] {
  const fixed = (english: string) => repoText(locale, english);
  return sources.map((source): RepositoryOverviewRow => {
    const origin = sourceOrigin(source, locale);
    const access = sourceAccess(source);
    const state = sourceStatus(source, locale);
    return {
      kind: "source", key: `source:${source.id}`, id: source.id, name: repositoryDisplayName(source.name), path: source.name,
      origin: source.connection ? origin.label : fixed(origin.label), originTitle: fixed(origin.title),
      access: fixed(access.label), accessTitle: fixed(access.title),
      status: fixed(state.label), statusTitle: fixed(state.title), tone: state.tone, canSetUp: Boolean(source.commit),
    };
  });
}
