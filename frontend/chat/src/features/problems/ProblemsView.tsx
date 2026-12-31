import { text, useLocale, type Locale } from "../../i18n/index";
import { facetLabels, problemError, problemNextStep, type Notice } from "./problemText";
import { useEffect, useRef, useState, type MouseEvent, type RefObject } from "react";

import { DataTable, type DataTableColumn } from "../../layout/DataTable";
import { EmptyLine } from "../../layout/EmptyLine";
import { SegmentedTabs } from "../../layout/SegmentedTabs";
import { StatusLabel } from "../../layout/StatusLabel";
import { TimeText } from "../format/TimeText";
import { ActionMenu } from "../workflowSurfaces/ActionMenu";
import { acknowledgeProblem, isRefusal } from "./problemsApi";
import { kindFacetTabs, severityFacetTabs, sortProblems } from "./problemsFacets";
import { countText, severityLabel, type Problem, type ProblemRef } from "./problemsModel";
import type { ProblemsReturn } from "./problemsReturn";
import { useProblems, type LoadedProblems } from "./useProblems";

// E5 Problems: one table of what is broken, each row linking the one place to fix it. The admin scope covers the
// platform (or one Workspace through the filter) and can hide a problem until it happens again; the Workspace
// scope is what a Workspace's members see (the future Workspace page reuses it).

export type ProblemsScope = { kind: "admin"; workspaceId?: string } | { kind: "workspace"; workspaceId: string };
export type FollowedFix = { kind: string; severity: string; key: string; title: string };

export function ProblemsView({ scope, showWorkspace = true, initialKind = "", returned = null, onReturned, onFollowFix }: {
  scope: ProblemsScope; showWorkspace?: boolean; initialKind?: string;
  // What was shown when a fix was followed: its filters are restored and its row is looked up once.
  returned?: ProblemsReturn | null; onReturned?: () => void; onFollowFix?: (fix: FollowedFix) => void;
}) {
  const locale = useLocale();
  const [followed] = useState(returned);
  const [kind, setKind] = useState(followed?.kind ?? initialKind);
  const [severity, setSeverity] = useState(followed?.severity ?? "");
  const [notice, setNotice] = useState<Notice | null>(null);
  const { loaded, load } = useProblems(scope.kind, scope.workspaceId ?? "", kind, severity);
  const followedLink = useReturnToFix(followed, loaded, setNotice, onReturned);

  const hide = async (problem: Problem) => {
    setNotice(await hideProblem(problem));
    await load();
  };
  const followFix = (problem: Problem, event: MouseEvent) => {
    // A link opened in a new tab leaves this page as it is.
    if (event.metaKey || event.ctrlKey || event.shiftKey) return;
    onFollowFix?.({ kind, severity, key: problem.key, title: problem.title });
  };

  if (loaded?.kind === "error") {
    return <EmptyLine text={loaded.notice[locale]} action={{ label: text(locale, "Try again", "Erneut versuchen"), onClick: () => void load() }} testId="problems-error" />;
  }
  const current = loaded !== null && loaded.filters.kind === kind && loaded.filters.severity === severity;
  const rows = sortProblems(loaded?.list.problems ?? []);
  const filtered = Boolean(kind || severity);
  const total = loaded ? loaded.list.counts.problem + loaded.list.counts.attention : 0;

  return (
    <div className="problems" data-testid="problems-view">
      {notice ? <p className="problems__notice" role="status" data-testid="problems-notice">{notice[locale]}</p> : null}
      {loaded ? <ProblemFilters loaded={loaded} kind={kind} setKind={setKind} severity={severity} setSeverity={setSeverity} /> : null}
      {filtered && current ? (
        <p className="problems__notice" role="status" data-testid="problems-shown">{text(locale, `Showing ${rows.length} of ${total} problems.`, `${rows.length} von ${total} Problemen angezeigt.`)}</p>
      ) : null}
      <DataTable<Problem>
        label={text(locale, "Problems", "Probleme")}
        testId="problems-table"
        loading={!current}
        rows={rows}
        rowKey={(problem) => problem.key}
        selectedKey={followed?.key ?? null}
        empty={filtered
          ? { text: text(locale, "No problem matches this filter.", "Keine Probleme für diesen Filter."), testId: "problems-empty",
            action: { label: text(locale, "Show all", "Alle anzeigen"), onClick: () => { setKind(""); setSeverity(""); } } }
          : { text: text(locale, "No problems.", "Keine Probleme."), testId: "problems-empty" }}
        columns={problemColumns({ locale, showWorkspace, followedKey: followed?.key ?? "", followedLink, followFix })}
        rowMenu={scope.kind === "admin" ? (problem) => (
          <ActionMenu row={{ objectName: problem.title }}
            items={[{ label: text(locale, "Hide until it happens again", "Bis zum nächsten Auftreten ausblenden"), onSelect: () => void hide(problem) }]} />
        ) : undefined}
      />
    </div>
  );
}

async function hideProblem(problem: Problem): Promise<Notice> {
  try {
    await acknowledgeProblem(problem.key);
    return { en: `Hidden until it happens again: ${problem.title}`, de: `Bis zum nächsten Auftreten ausgeblendet: ${problem.title}` };
  } catch (error) {
    return isRefusal(error) ? problemError(error.message, error.status, error.code)
      : { en: "The problem could not be hidden.", de: "Das Problem konnte nicht ausgeblendet werden." };
  }
}

// Back from a fix: says whether the problem is still listed and, if so, puts the focus on its link again.
function useReturnToFix(followed: ProblemsReturn | null, loaded: LoadedProblems | null, setNotice: (notice: Notice) => void, onReturned?: () => void) {
  const link = useRef<HTMLAnchorElement>(null);
  const done = useRef(followed === null);
  useEffect(() => {
    if (done.current || !followed || loaded?.kind !== "ok") return;
    done.current = true;
    const open = loaded.list.problems.some((problem) => problem.key === followed.key);
    setNotice({ en: `${open ? "Still open" : "No longer listed"}: ${followed.title}`,
      de: `${open ? "Weiterhin offen" : "Nicht mehr aufgeführt"}: ${followed.title}` });
    if (open) link.current?.focus?.();
    onReturned?.();
  }, [followed, loaded, setNotice, onReturned]);
  return link;
}

// The kind and severity filters; each one's counts follow the other.
function ProblemFilters({ loaded, kind, setKind, severity, setSeverity }: {
  loaded: Extract<LoadedProblems, { kind: "ok" }>;
  kind: string; setKind: (kind: string) => void; severity: string; setSeverity: (severity: string) => void;
}) {
  const locale = useLocale();
  const { list, filters, ofKind, ofSeverity } = loaded;
  return (
    <div className="problems__filters">
      <SegmentedTabs label={text(locale, "Kind", "Art")} size="small" idPrefix="problems-kind" value={kind} testId="problems-kind"
        tabs={facetLabels(kindFacetTabs(list.counts, ofSeverity, filters.severity, kind), "kind", locale)} onChange={setKind} />
      <SegmentedTabs label={text(locale, "Severity", "Schweregrad")} size="small" idPrefix="problems-severity" value={severity} testId="problems-severity"
        tabs={facetLabels(severityFacetTabs(list.counts, ofKind, filters.kind), "severity", locale)} onChange={setSeverity} />
    </div>
  );
}

type ColumnOptions = {
  locale: Locale;
  showWorkspace: boolean; followedKey: string; followedLink: RefObject<HTMLAnchorElement>;
  followFix: (problem: Problem, event: MouseEvent) => void;
};

// The table's columns; the Workspace column only where problems of several Workspaces are listed.
function problemColumns({ locale, showWorkspace, followedKey, followedLink, followFix }: ColumnOptions): DataTableColumn<Problem>[] {
  return [
    { key: "severity", header: text(locale, "Severity", "Schweregrad"), nowrap: true, render: (problem) => {
      const state = severityLabel(problem.severity);
      return <StatusLabel label={text(locale, state.label, problem.severity === "problem" ? "Problem" : "Hinweis")} tone={state.tone} />;
    } },
    { key: "what", header: text(locale, "What", "Problem"), grow: true, render: (problem) => problem.title },
    ...(showWorkspace ? [{ key: "workspace", header: "Workspace", nowrap: true,
      render: (problem: Problem) => workspaceText(problem.workspace, locale) }] : []),
    { key: "since", header: text(locale, "Since", "Seit"), nowrap: true, render: (problem) => <TimeText value={problem.since} mode="recent" /> },
    { key: "count", header: text(locale, "Count", "Anzahl"), nowrap: true, align: "end", render: (problem) => problem.count > 1 ? countText(problem.count) : text(locale, "once", "einmal") },
    { key: "fix", header: text(locale, "Fix", "Behebung"), minWidth: "10rem", render: (problem) => (problem.fix
      ? <a className="ds-link-button" href={problem.fix.href} data-testid="problems-fix"
          ref={problem.key === followedKey ? followedLink : undefined}
          onClick={(event) => followFix(problem, event)}>{problem.fix.label}</a>
      : <span className="problems__no-fix">{problemNextStep(problem, locale)}</span>) },
  ];
}

function workspaceText(workspace: ProblemRef | null, locale: Locale): string {
  return workspace ? workspace.name : text(locale, "Platform", "Plattform");
}

/** What a Workspace's members see; ready for the Workspace page. */
export function WorkspaceProblems({ workspaceId }: { workspaceId: string }) {
  return <ProblemsView scope={{ kind: "workspace", workspaceId }} showWorkspace={false} />;
}
