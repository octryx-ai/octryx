import { useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../i18n/index";
import { SidePanel } from "../../layout/SidePanel";
import { loadWorkspaceProblems } from "../../features/problems/problemsApi";
import { WorkspaceProblems } from "../../features/problems/ProblemsView";
import type { ProblemList } from "../../features/problems/problemsModel";
import { KNOWLEDGE_PROBLEM_KINDS, WORK_PROBLEM_KINDS, workProblemsLine, type WorkProblemsLine as ProblemsLine } from "./workProblemsModel";
import { knowledgeDocumentsHref } from "../chatOnboarding";

/** The model decides what the line is about; German counts the same problems by severity. */
function lineText(locale: Locale, line: NonNullable<ProblemsLine>, list: ProblemList): string {
  if (locale !== "de") return line.text;
  const kinds = line.target === "knowledge" ? KNOWLEDGE_PROBLEM_KINDS : WORK_PROBLEM_KINDS;
  const counted = list.problems.filter((problem) => kinds.includes(problem.kind)
    || (line.target === "work" && problem.kind === "device" && problem.object?.type === "device_job"));
  const named = (count: number) => `${count} ${count === 1 ? "Problem" : "Probleme"}`;
  if (line.target === "knowledge") return `${named(counted.length)} in Knowledge`;
  const problems = counted.filter((problem) => problem.severity === "problem").length;
  const attention = counted.length - problems;
  return `Work: ${[
    problems ? named(problems) : "",
    attention ? `${attention} ${attention === 1 ? "braucht" : "brauchen"} Aufmerksamkeit` : "",
  ].filter(Boolean).join(", ")}`;
}

// One quiet line in the Work header when the active Workspace has problems; "Show" lists them in the side panel.
// Unavailable (404, not a member) or none: nothing is shown.
export function WorkProblemsLine({ workspaceId, reloadKey }: { workspaceId: string; reloadKey?: number }) {
  const locale = useLocale();
  const [list, setList] = useState<ProblemList | null>(null);
  const [open, setOpen] = useState(false);

  useEffect(() => {
    let current = true;
    setList(null);
    if (!workspaceId) return () => { current = false; };
    (async () => {
      try {
        const next = await loadWorkspaceProblems(workspaceId);
        if (current) setList(next);
      } catch {
        if (current) setList(null);
      }
    })();
    return () => { current = false; };
  }, [workspaceId, reloadKey]);

  const line = workProblemsLine(list);
  if (!line || !list) return null;
  return (
    <>
      <p className={`work-problems-line work-problems-line--${line.tone}`} data-testid="work-problems-line">
        <span>{lineText(locale, line, list)}</span>
        <span aria-hidden="true"> · </span>
        {line.target === "knowledge" ? (
          <a className="work-problems-line__show" href={knowledgeDocumentsHref(workspaceId)} data-testid="work-problems-knowledge">
            {text(locale, "Open Knowledge", "Knowledge öffnen")}
          </a>
        ) : (
          <button type="button" className="work-problems-line__show" onClick={() => setOpen(true)}>
            {text(locale, "Show", "Anzeigen")}
          </button>
        )}
      </p>
      {open ? (
        <SidePanel title={text(locale, "Problems in this Workspace", "Probleme in diesem Workspace")} onClose={() => setOpen(false)} testId="work-problems">
          <WorkspaceProblems workspaceId={workspaceId} />
        </SidePanel>
      ) : null}
    </>
  );
}
