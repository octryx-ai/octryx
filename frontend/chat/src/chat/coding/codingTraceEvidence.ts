// What the trace steps read from a run's evidence: its workspace records and the repository, branch and pull request links.
import type { CodingSessionDetailData } from "./codingTypes";
import { recordValue } from "./codingSessionValues";
import type { WorkChangePlan } from "../work/workChangePlanTypes";
import type { WorkCodingWorkspace } from "../work/workCodingPipelineTypes";

export type TraceLink = { label: string; href?: string | null };

export function workspaceRecords(detail: CodingSessionDetailData | null): WorkCodingWorkspace[] {
  const run = detail?.pipelineTrace?.run;
  const summary = recordValue(run?.summary);
  const recoveryState = recordValue(run?.recovery_state);
  return [
    ...arrayValue(summary?.workspaces),
    ...arrayValue(recoveryState?.workspaces),
  ].filter(isWorkspaceRecord);
}

function isWorkspaceRecord(value: unknown): value is WorkCodingWorkspace {
  const workspace = recordValue(value);
  return Boolean(
    workspace &&
      typeof workspace.id === "string" &&
      typeof workspace.work_item_id === "string" &&
      typeof workspace.status === "string",
  );
}

export function workspaceStatus(workspaces: WorkCodingWorkspace[]): string {
  const prepared = workspaces.filter((workspace) => workspace.status === "prepared").length;
  if (prepared === workspaces.length) return "prepared";
  if (prepared > 0) return "partially prepared";
  return workspaces[0]?.status || "recorded";
}

export function repositoryLinksFromPlan(latestPlan: WorkChangePlan | null): TraceLink[] {
  return uniqueRecords(
    (latestPlan?.affected_repositories || []).map((entry) => {
      const repository = recordValue(entry);
      const label = stringValue(repository?.repository_name || repository?.name);
      const href = stringValue(repository?.repository_url || repository?.url);
      return { label, href };
    }),
  );
}

export function branchLinksFromUnits(
  detail: CodingSessionDetailData | null,
  latestPlan: WorkChangePlan | null,
): TraceLink[] {
  const repositoryUrls = new Map(repositoryLinksFromPlan(latestPlan).map((entry) => [entry.label, entry.href || ""]));
  return uniqueRecords(
    (detail?.changeUnits || []).map((unit) => ({
      label: unit.branch_name,
      href: branchBrowseUrl(repositoryUrls.get(unit.repository_name), unit.branch_name),
    })),
  );
}

function branchBrowseUrl(repositoryUrl?: string | null, branchName?: string | null): string | null {
  const branch = String(branchName || "").trim();
  const rawUrl = String(repositoryUrl || "").trim();
  if (!branch || !isHttpUrl(rawUrl)) return null;
  const browseUrl = rawUrl.includes("/browse") ? rawUrl : `${rawUrl.replace(/\/$/, "")}/browse`;
  const separator = browseUrl.includes("?") ? "&" : "?";
  return `${browseUrl}${separator}at=${encodeURIComponent(`refs/heads/${branch}`)}`;
}

export function compactUrlLabel(url: string): string {
  const value = url.trim();
  if (!isHttpUrl(value)) return value;
  const pullRequestMatch = value.match(/pull-requests\/([^/?#]+)/i);
  if (pullRequestMatch) return `PR ${pullRequestMatch[1]}`;
  const parts = value.split("/").filter(Boolean);
  return parts.slice(-2).join("/") || value;
}

export function uniqueStrings(values: string[]): string[] {
  const seen = new Set<string>();
  return values.filter((value) => {
    const normalized = value.trim();
    if (!normalized || seen.has(normalized)) return false;
    seen.add(normalized);
    return true;
  });
}

function uniqueRecords(records: TraceLink[]): TraceLink[] {
  const seen = new Set<string>();
  return records.filter((record) => {
    const key = `${record.label}:${record.href || ""}`;
    if (!record.label || seen.has(key)) return false;
    seen.add(key);
    return true;
  });
}

export function stringValue(value: unknown): string {
  return typeof value === "string" ? value : "";
}

function arrayValue(value: unknown): unknown[] {
  if (Array.isArray(value)) return value;
  if (value == null || value === "") return [];
  return [value];
}

export function isHttpUrl(value: string): boolean {
  return /^https?:\/\//i.test(value);
}
