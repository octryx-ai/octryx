import { KeyValue, Section } from "../../work/WorkSourceParts";

import { text, useLocale, type Locale } from "../../../i18n/index";
import type { ProjectOption } from "../../../chatOptionTypes";
import {
  boardText,
  commentsView,
  safeHttpUrl,
  sprintGoal,
  sprintText,
  statusMappingText,
  workspaceName,
} from "../../work/workItemDetailModel";
import { assigneeText, itemTime, stateText } from "../../work/WorkItemDetailText";
import { personLabel, reporterLabel, watcherLabels } from "../../work/workPeople";
import { JiraWikiText } from "./JiraWikiText";
import type { WorkItem } from "../../work/workItemTypes";

type JiraSourceProps = {
  item: WorkItem;
  projects: ProjectOption[];
  acceptanceCriteria: string;
  // The detail shows the request on Overview and the Jira fields and comments on its Jira tab.
  part?: "all" | "request" | "fields";
};

// The Jira side of a Work Item detail: the request and comments rendered from Jira's wiki markup (JiraWikiText, never
// HTML), the Jira fields with people, sprint, board and Workspace by name, and the synced Jira comments (read-only).
export function WorkItemJiraSource({ item, projects, acceptanceCriteria, part = "all" }: JiraSourceProps) {
  const locale = useLocale();
  const criteria = acceptanceCriteria.trim();
  return (
    <>
      {part !== "fields" ? (
        <Section title={text(locale, "Request", "Anforderung")}>
          <JiraWikiText text={item.description} testId="work-request-text"
            empty={text(locale, "No Jira description captured.", "Keine Jira-Beschreibung erfasst.")} />
          {/* Shown only when there are criteria: a lone "-" under the request is noise. */}
          {criteria && criteria !== "-" ? (
            <dl className="work-detail__facts">
              <KeyValue label={text(locale, "Acceptance criteria", "Akzeptanzkriterien")} value={acceptanceCriteria} />
            </dl>
          ) : null}
        </Section>
      ) : null}
      {part !== "request" ? (
        <>
          <JiraFields item={item} projects={projects} locale={locale} />
          <Section title={text(locale, "Jira Comments", "Jira-Kommentare")}>
            <Comments item={item} locale={locale} />
          </Section>
        </>
      ) : null}
    </>
  );
}

function sprintWithGoal(locale: Locale, sprint: unknown): string {
  const goal = sprintGoal(sprint);
  return goal ? `${sprintText(sprint)} · ${text(locale, "goal", "Ziel")}: ${goal}` : sprintText(sprint);
}

function jiraFacts(locale: Locale, item: WorkItem, projects: ProjectOption[]): [string, string | null | undefined][] {
  const say = (english: string, german: string) => text(locale, english, german);
  return [
    ["Workspace", item.project_id ? workspaceName(item.project_id, projects) : say("No Workspace", "Kein Workspace")],
    [say("Project", "Projekt"), item.source_project_key],
    ["Status", item.source_status],
    [say("Issue type", "Vorgangstyp"), item.issue_type],
    [say("Priority", "Priorität"), item.priority],
    [say("Assignee", "Zugewiesen an"), assigneeText(locale, item)],
    [say("Reporter", "Gemeldet von"), reporterLabel(item)],
    [say("Watchers", "Beobachtet von"), watcherLabels(item).join(", ")],
    [say("Fix version", "Zielversion"), (item.fix_versions || []).join(", ")],
    [say("Components", "Komponenten"), (item.components || []).join(", ")],
    ["Labels", (item.labels || []).join(", ")],
    ["Sprint", sprintWithGoal(locale, item.sprint)],
    ["Board", boardText(item.board)],
    [say("Parent", "Übergeordnet"), item.parent_key],
    ["Epic", item.epic_key],
    [say("Created", "Erstellt"), itemTime(locale, item.source_created_at)],
    [say("Updated", "Aktualisiert"), itemTime(locale, item.last_source_updated_at)],
  ];
}

const MAPPING_DE: Record<string, string> = {
  configured: "aus der Statuszuordnung dieses Intakes",
  builtin: "aus dem eingebauten Jira-Statusvokabular",
  unmapped: "nicht zugeordnet: Der Status ist unbekannt, daher bleibt der Vorgang im Eingang",
};

function mappingText(locale: Locale, item: WorkItem): string | null {
  const english = statusMappingText(item);
  if (!english || locale !== "de") return english;
  const { source, category } = item.status_mapping ?? {};
  if (source === "status_category") {
    return `aus der Jira-Statuskategorie${category ? ` „${category}“` : ""} (der Status selbst ist nicht zugeordnet)`;
  }
  return MAPPING_DE[source ?? ""] ?? english;
}

function JiraFields({ item, projects, locale }: { item: WorkItem; projects: ProjectOption[]; locale: Locale }) {
  const mapping = mappingText(locale, item);
  const sourceUrl = safeHttpUrl(item.source_url);
  const state = text(locale, item.work_state.replace(/_/g, " "), stateText(locale, item.work_state));
  return (
    <Section title={text(locale, "Jira Source", "Jira-Quelle")}>
      <dl className="work-detail__kv-grid">
        {jiraFacts(locale, item, projects).map(([label, value]) => <KeyValue key={label} label={label} value={value} />)}
      </dl>
      {mapping ? (
        <p className="work-detail__empty" data-testid="work-status-mapping">
          {text(locale, "Work state", "Arbeitsstatus")} {state}: {mapping}.
        </p>
      ) : null}
      {sourceUrl ? (
        <a className="work-detail__source-link" href={sourceUrl} target="_blank" rel="noopener noreferrer">
          {text(locale, "Open Jira source", "Jira-Quelle öffnen")}
        </a>
      ) : null}
    </Section>
  );
}

function olderText(locale: Locale, shown: number, older: number): string {
  return text(locale, `Showing the last ${shown} comments; ${older} older ${older === 1 ? "one is" : "ones are"} only in Jira.`,
    `Die letzten ${shown} Kommentare; ${older === 1 ? "1 älterer ist" : `${older} ältere sind`} nur in Jira.`);
}

function Comments({ item, locale }: { item: WorkItem; locale: Locale }) {
  const view = commentsView(item);
  if (view.state === "not_reported") {
    return (
      <p className="work-detail__empty">
        {text(locale, "This server does not sync Jira comments yet.", "Dieser Server synchronisiert noch keine Jira-Kommentare.")}
      </p>
    );
  }
  if (!view.comments.length) return <p className="work-detail__empty">{text(locale, "No comments in Jira.", "Keine Kommentare in Jira.")}</p>;
  return (
    <>
      {view.older ? <p className="work-detail__empty">{olderText(locale, view.comments.length, view.older)}</p> : null}
      <ul className="work-detail__object-list" data-testid="work-comments">
        {view.comments.map((comment) => {
          const link = safeHttpUrl(comment.url);
          return (
            <li key={comment.id}>
              <strong>{personLabel(comment.author, comment.author_display) || text(locale, "Unknown author", "Unbekannt")}</strong>
              {" · "}
              {itemTime(locale, comment.created)}
              {link ? (
                <>{" · "}<a href={link} target="_blank" rel="noopener noreferrer">{text(locale, "Open in Jira", "In Jira öffnen")}</a></>
              ) : null}
              <JiraWikiText text={comment.body} empty={text(locale, "(empty comment)", "(leerer Kommentar)")} />
            </li>
          );
        })}
      </ul>
    </>
  );
}
