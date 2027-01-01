import { text, useLocale, type Locale } from "../../i18n/index";
import type { ProjectOption } from "../../chatOptionTypes";
import { providerWork } from "../providers/installedWork";
import type { WorkSourceProps as SourceProps } from "../providers/workTypes";
import { boardText, commentsView, safeHttpUrl, sprintText, workspaceName } from "./workItemDetailModel";
import { assigneeText, itemTime, sourceTabText } from "./WorkItemDetailText";
import { KeyValue, PlainText, Section } from "./WorkSourceParts";
import type { WorkItem } from "./workItemTypes";
import { personLabel, reporterLabel } from "./workPeople";

export function WorkItemSource(props: SourceProps) {
  const key = props.item.source_type?.trim().toLowerCase();
  const Source = providerWork.find((pack) => pack.key === key)?.Source;
  if (Source) return <Source {...props} />;
  return props.part === "request" ? <NeutralRequest {...props} /> : <NeutralFields {...props} />;
}

function NeutralRequest({ item, acceptanceCriteria }: SourceProps) {
  const locale = useLocale();
  const criteria = acceptanceCriteria.trim();
  return (
    <Section title={text(locale, "Request", "Anforderung")}>
      <PlainText text={item.description} empty={text(locale, "No description captured.", "Keine Beschreibung erfasst.")} testId="work-request-text" />
      {criteria && criteria !== "-" ? (
        <dl className="work-detail__facts"><KeyValue label={text(locale, "Acceptance criteria", "Akzeptanzkriterien")} value={criteria} /></dl>
      ) : null}
    </Section>
  );
}

function neutralFacts(locale: Locale, item: WorkItem, projects: ProjectOption[]): [string, string][] {
  const say = (english: string, german: string) => text(locale, english, german);
  const optional: [string, string | null | undefined][] = [
    [say("Project", "Projekt"), item.source_project_key], ["Status", item.source_status], [say("Type", "Typ"), item.issue_type],
    [say("Priority", "Priorität"), item.priority], ["Labels", (item.labels || []).join(", ")],
    [say("Components", "Komponenten"), (item.components || []).join(", ")],
    [say("Fix version", "Zielversion"), (item.fix_versions || []).join(", ")], ["Sprint", sprintText(item.sprint)],
    ["Board", boardText(item.board)], [say("Parent", "Übergeordnet"), item.parent_key], ["Epic", item.epic_key],
  ];
  const shown = optional.filter((entry): entry is [string, string] => Boolean(entry[1]) && entry[1] !== "-");
  return [
    ["Workspace", item.project_id ? workspaceName(item.project_id, projects) : say("No Workspace", "Kein Workspace")],
    [say("Assignee", "Zugewiesen an"), assigneeText(locale, item)], [say("Reporter", "Gemeldet von"), reporterLabel(item)],
    ...shown, [say("Updated", "Aktualisiert"), itemTime(locale, item.last_source_updated_at || item.updated_at)],
  ];
}

function NeutralFields({ item, projects }: SourceProps) {
  const locale = useLocale();
  const url = safeHttpUrl(item.source_url);
  return (
    <>
      <Section title={sourceTabText(locale, item.source_type)}>
        <dl className="work-detail__kv-grid">
          {neutralFacts(locale, item, projects).map(([label, value]) => <KeyValue key={label} label={label} value={value} />)}
        </dl>
        {url ? (
          <a className="work-detail__source-link" href={url} target="_blank" rel="noopener noreferrer">
            {text(locale, "Open source", "Quelle öffnen")}
          </a>
        ) : null}
      </Section>
      <NeutralComments item={item} />
    </>
  );
}

function NeutralComments({ item }: { item: WorkItem }) {
  const locale = useLocale();
  const view = commentsView(item);
  if (view.state === "not_reported" || !view.comments.length) return null;
  const shown = view.comments.length;
  return (
    <Section title={text(locale, "Comments", "Kommentare")}>
      {view.older ? (
        <p className="work-detail__empty">
          {text(locale, `Showing the last ${shown} comments of ${shown + view.older}.`, `Die letzten ${shown} von ${shown + view.older} Kommentaren.`)}
        </p>
      ) : null}
      <ul className="work-detail__object-list" data-testid="work-comments">
        {view.comments.map((comment) => (
          <li key={comment.id}>
            <strong>{personLabel(comment.author, comment.author_display) || text(locale, "Unknown author", "Unbekannt")}</strong>
            {" · "}{itemTime(locale, comment.created)}
            <PlainText text={comment.body} empty={text(locale, "(empty comment)", "(leerer Kommentar)")} />
          </li>
        ))}
      </ul>
    </Section>
  );
}
