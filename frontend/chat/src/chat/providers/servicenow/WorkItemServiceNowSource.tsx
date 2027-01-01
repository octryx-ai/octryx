import { text, useLocale } from "../../../i18n/index";
import type { ProjectOption } from "../../../chatOptionTypes";
import { workspaceName } from "../../work/workItemDetailModel";
import { itemTime } from "../../work/WorkItemDetailText";
import type { WorkItem } from "../../work/workItemTypes";
import { KeyValue, PlainText, Section } from "../../work/WorkSourceParts";
import { serviceNowSourceView } from "./workSource";

// The ServiceNow side of a Work Item detail (D): the request text, the record's fields by name and the link to
// the record. Read-only: nothing here writes to ServiceNow.
export function WorkItemServiceNowSource({ item, projects, part = "all" }: {
  item: WorkItem; projects: ProjectOption[];
  // The request on the detail's Overview, the record's fields on its ServiceNow tab.
  part?: "all" | "request" | "fields";
}) {
  const locale = useLocale();
  const say = (english: string, german: string) => text(locale, english, german);
  const view = serviceNowSourceView(item);
  const table = view.table === "Change request" ? say(view.table, "Änderungsantrag") : view.table;
  return (
    <>
      {part !== "fields" ? (
        <Section title={say("Request", "Anforderung")}>
          <PlainText text={item.description} testId="work-request-text"
            empty={say("No ServiceNow description captured.", "Keine ServiceNow-Beschreibung erfasst.")} />
        </Section>
      ) : null}
      {part !== "request" ? (
        <Section title={say("ServiceNow Source", "ServiceNow-Quelle")}>
          <dl className="work-detail__kv-grid" data-testid="servicenow-source">
            <KeyValue label="Workspace" value={workspaceName(item.project_id, projects)} />
            <KeyValue label={say("Number", "Nummer")} value={view.number} />
            <KeyValue label={say("Record type", "Datensatztyp")} value={table} />
            <KeyValue label={say("State", "Status")} value={view.state} />
            <KeyValue label={say("Priority", "Priorität")} value={view.priority} />
            <KeyValue label={say("Assignment group", "Zuständige Gruppe")} value={view.assignmentGroup} />
            <KeyValue label={say("Assigned to", "Zugewiesen an")} value={view.assignedTo} />
            <KeyValue label={say("Opened", "Eröffnet")} value={view.openedAt ? itemTime(locale, view.openedAt) : ""} />
          </dl>
          {view.url ? (
            <a className="work-detail__source-link" href={view.url} target="_blank" rel="noopener noreferrer" data-testid="servicenow-link">
              {say("Open in ServiceNow", "In ServiceNow öffnen")}
            </a>
          ) : null}
        </Section>
      ) : null}
    </>
  );
}
