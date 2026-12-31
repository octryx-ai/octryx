import {
  setupText, type RepositorySource, type WorkspaceRepository,
} from "../../../features/projectsTab/repositories/workspaceRepositoriesApi";
import { text as say, type Locale } from "../../../i18n/index";
import { repoText } from "./repositoriesGerman";
import { connectionTypeLabel, repositoryDisplayName, sourceRows, type RepositoryOverviewRow } from "./repositoryPresenter";

export function repositoryMatchKey(name: string): string {
  return repositoryDisplayName(name).toLowerCase();
}

function capitalised(text: string): string {
  return text ? text.charAt(0).toUpperCase() + text.slice(1) : text;
}

export function recordSetup(record: WorkspaceRepository): { text: string; missing: boolean } {
  const summary = record.coding_setup ?? { configured: [], missing: [] };
  const { text, missing } = setupText({ configured: summary.configured ?? [], missing: summary.missing ?? [] });
  return { text: capitalised(text || "not set up"), missing: missing || !text };
}

export function recordOrigin(record: WorkspaceRepository, locale: Locale = "en"): { label: string; title: string } {
  const kind = record.source?.kind || record.provider || "";
  if (kind === "knowledge_source") {
    return { label: repoText(locale, "Knowledge source"), title: repoText(locale, "Created from a Knowledge git source.") };
  }
  if (!kind) return { label: repoText(locale, "Repository record"), title: repoText(locale, "A repository record of this Workspace.") };
  const label = connectionTypeLabel(kind);
  return { label, title: say(locale, `A ${label} repository recorded under Admin › Workspace › Repositories.`,
    `Ein ${label}-Repository, erfasst unter Admin › Workspace › Repositorys.`) };
}

function hasRecordShape(record: WorkspaceRepository): boolean {
  return typeof record?.id === "string" && typeof record?.name === "string";
}

/** When several records name one repository, the first is listed. */
export function workspaceRepositoryRows(records: WorkspaceRepository[], sources: RepositorySource[],
  locale: Locale = "en"): RepositoryOverviewRow[] {
  const usable = records.filter(hasRecordShape);
  const byName = new Map<string, WorkspaceRepository>();
  for (const record of usable) {
    const key = repositoryMatchKey(record.name);
    if (!byName.has(key)) byName.set(key, record);
  }
  const joined = new Set<string>();
  const fromSources = sourceRows(sources, locale).map((row): RepositoryOverviewRow => {
    const record = byName.get(repositoryMatchKey(row.path));
    if (!record) return { ...row, branch: null, setup: null, recordId: null };
    joined.add(record.id);
    return { ...row, canSetUp: false, branch: record.default_branch || null,
      branchFromSource: record.default_branch_from === "knowledge_source", setup: recordSetup(record), recordId: record.id };
  });
  const ownRecords = usable.filter((record) => !joined.has(record.id) && byName.get(repositoryMatchKey(record.name)) === record)
    .map((record): RepositoryOverviewRow => {
      const origin = recordOrigin(record, locale);
      return {
        kind: "record", key: `record:${record.id}`, id: record.id, name: repositoryDisplayName(record.name), path: record.name,
        origin: origin.label, originTitle: origin.title, access: "–", accessTitle: repoText(locale, "Not read through a Knowledge source."),
        status: "–", statusTitle: "", tone: "neutral", canSetUp: false, branch: record.default_branch || null,
        branchFromSource: record.default_branch_from === "knowledge_source", setup: recordSetup(record), recordId: record.id,
      };
    });
  return [...ownRecords, ...fromSources];
}
