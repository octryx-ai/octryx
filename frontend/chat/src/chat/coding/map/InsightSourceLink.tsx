import { text, useLocale } from "../../../i18n/index";
import type { ChangeInsight } from "./api";
import { githubIssue } from "./insightSource";

/** The work item when one is linked, else the GitHub issue. Without a verified source there is no link. */
export function InsightSourceLink({ insight, workspaceId }: { insight: ChangeInsight; workspaceId: string }) {
  const locale = useLocale();
  const { work_item_id: id, work_item_title: title } = insight;
  if (id) return <WorkItemLink id={id} title={title} workspaceId={workspaceId} />;
  const issue = githubIssue(insight);
  if (!issue) return null;
  return (
    <a href={issue.url} target="_blank" rel="noopener noreferrer" data-testid="github-issue-link">
      {text(locale, "Open GitHub issue", "GitHub-Issue öffnen")}{`: ${issue.name}`}{title ? ` · ${title}` : null}
      <span className="ds-visually-hidden">{text(locale, " (opens in a new tab)", " (öffnet in einem neuen Tab)")}</span>
    </a>
  );
}

/** The item belongs to the inspected Workspace, which the address of this page does not always name. */
function WorkItemLink({ id, title, workspaceId }: { id: string; title?: string; workspaceId: string }) {
  const locale = useLocale();
  const query = new URLSearchParams({ area: "work", work_item_id: id, work_item_view: "page", workspace_id: workspaceId });
  return (
    <a href={"/chat?" + query} target="_blank" rel="noopener noreferrer">
      {text(locale, "Open work item", "Aufgabe öffnen")}{title ? `: ${title}` : null}
    </a>
  );
}
