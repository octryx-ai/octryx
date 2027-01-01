import { kindLabel, kindTabs, severityTabs, type Problem, type ProblemCounts } from "./problemsModel";

// The server's counts ignore the kind and severity filters. Each filter's own counts must follow the other filter, so
// they are counted from that other filter's rows; when the server returned fewer rows than it counts, they stay unknown.

export type FacetTab = { key: string; label: string; count?: number };

function countRows(rows: Problem[]): ProblemCounts {
  const counts: ProblemCounts = { problem: 0, attention: 0, byKind: {} };
  for (const row of rows) {
    counts[row.severity] += 1;
    counts.byKind[row.kind] = (counts.byKind[row.kind] ?? 0) + 1;
  }
  return counts;
}

/** The kind counts under the chosen severity; `rows` are the problems of that severity, any kind. */
export function kindFacetTabs(server: ProblemCounts, rows: Problem[] | null, severity: string, kind: string): FacetTab[] {
  const expected = severity === "problem" ? server.problem : server.attention;
  const counts = !severity ? server : rows && rows.length >= expected ? countRows(rows) : null;
  const tabs: FacetTab[] = kindTabs(server).map(({ key, label }) => ({ key, label }));
  if (kind && !tabs.some((tab) => tab.key === kind)) tabs.push({ key: kind, label: kindLabel(kind) });
  return tabs.map((tab) => ({
    ...tab, count: counts ? (tab.key ? counts.byKind[tab.key] ?? 0 : counts.problem + counts.attention) : undefined,
  }));
}

/** The severity counts under the chosen kind; `rows` are the problems of that kind, any severity. */
export function severityFacetTabs(server: ProblemCounts, rows: Problem[] | null, kind: string): FacetTab[] {
  if (!kind) return severityTabs(server);
  const complete = rows !== null && rows.length >= (server.byKind[kind] ?? 0);
  return complete ? severityTabs(countRows(rows)) : severityTabs(server).map(({ key, label }) => ({ key, label }));
}

const startOf = (problem: Problem) => {
  const time = problem.since ? Date.parse(problem.since) : NaN;
  return Number.isNaN(time) ? Number.MAX_SAFE_INTEGER : time;
};

/** Problems before attention, the longest open first. */
export function sortProblems(problems: Problem[]): Problem[] {
  return [...problems].sort((left, right) =>
    Number(right.severity === "problem") - Number(left.severity === "problem") || startOf(left) - startOf(right));
}

export const noFixText = (problem: Problem) => `No direct link. Look under ${kindLabel(problem.kind)}.`;
