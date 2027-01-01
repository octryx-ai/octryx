import { safeHttpUrl } from "../../work/workItemDetailModel";
import type { WorkItem } from "../../work/workItemTypes";

const text = (value: unknown): string => {
  if (typeof value === "string") return value.trim();
  // ServiceNow display values may come as {display_value, value}.
  if (value && typeof value === "object") {
    const record = value as Record<string, unknown>;
    return text(record.display_value ?? record.name ?? record.value);
  }
  return "";
};

const TABLE_LABEL: Record<string, string> = { incident: "Incident", change_request: "Change request" };

export type ServiceNowSourceView = {
  number: string;
  table: string;
  state: string;
  priority: string;
  assignmentGroup: string;
  assignedTo: string;
  openedAt: string | null;
  url: string | null;
};

/** The ServiceNow fields of an item, read from the item and its `source_fields`; never a raw object. */
export function serviceNowSourceView(item: WorkItem): ServiceNowSourceView {
  const fields = (item.source_fields || {}) as Record<string, unknown>;
  const table = text(fields.table) || text(fields.sys_class_name);
  return {
    number: item.source_key,
    table: TABLE_LABEL[table] ?? table,
    state: text(item.source_status) || text(fields.state),
    priority: text(item.priority) || text(fields.priority),
    assignmentGroup: text(fields.assignment_group),
    assignedTo: text(fields.assigned_to) || text(item.assignee_display) || text(item.assignee),
    openedAt: text(fields.opened_at) || text(item.source_created_at) || null,
    url: safeHttpUrl(item.source_url),
  };
}
