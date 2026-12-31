import type { Presentation } from "../presentationTypes";

export const presentation: Presentation = {
  connectionErrors: {
    jira_sync_failed: "Fetching tickets from Jira failed.",
  },
  triggerLabels: {
    "jira.status": "Jira status changed",
  },
  syncReasonsDe: {
    release_project_key_invalid: "kein Jira-Projektschlüssel (Großbuchstaben, Ziffern, Unterstrich)",
  },
  flowLabels: {
    "jira.changed": "Ein Jira-Vorgang ändert sich (Webhook)",
  },
  taskNames: {
    secure_work_jira_sync: ["Jira intake sync", "Jira-Aufnahme abgleichen"],
  },
  actions: {
    "jira.create_issue": ["Creates the Jira issue", "Erstellt das Jira-Ticket"],
    "jira.transition": ["Moves the Jira issue", "Verschiebt das Jira-Ticket"],
    "jira.comment": ["Comments on the Jira issue", "Kommentiert das Jira-Ticket"],
  },
  events: {
    "jira.status": ["Jira status changed", "Jira-Status geändert"],
  },
  families: {
    jira: { label: "Jira", slot: 1, icon: "M3 5h18v5a2 2 0 0 0 0 4v5H3v-5a2 2 0 0 0 0-4Z" },
  },
  sourceSettings: {
    jira: { field: "project_key", label: "Jira project key", labelDe: "Jira-Projektschlüssel", placeholder: "OPS" },
    jsm: { field: "project_key", label: "Service desk project key", labelDe: "Service-Desk-Projektschlüssel", placeholder: "OPS" },
  },
  scopeKinds: {
    jira_project: { group: "jira", label: "Jira project", german: "Jira-Projekt" },
    jira_issue: { group: "jira", label: "Issue", german: "Jira-Vorgang" },
  },
  reporterErrors: {
    not_a_jira_item: "only Jira items take reporter questions",
    jira_write_back_disabled: "the item's workflow does not write back to Jira",
    jira_mapping_not_synced: "the item's current state does not sync back to Jira",
    scope_not_allowed: "the issue is outside the Jira projects this connection may write to",
    jira_not_configured: "the Jira connection is not configured",
    reporter_unresolved: "the reporter could not be found in Jira",
  },
  reporterErrorsDe: {
    not_a_jira_item: "nur Jira-Vorgänge nehmen Rückfragen an",
    jira_write_back_disabled: "der Workflow des Vorgangs schreibt nicht nach Jira zurück",
    jira_mapping_not_synced: "der aktuelle Status des Vorgangs wird nicht nach Jira übertragen",
    scope_not_allowed: "der Vorgang liegt außerhalb der Jira-Projekte, in die diese Verbindung schreiben darf",
    jira_not_configured: "die Jira-Verbindung ist nicht konfiguriert",
    reporter_unresolved: "die meldende Person wurde in Jira nicht gefunden",
  },
  catalog: ["Jira Cloud or Server/Data Center: base URL and authentication (Atlassian Cloud email and API token, username and password, personal access token, or OpenID Connect client credentials).", "Jira Cloud, Server oder Data Center anbinden und die Anmeldemethode auswählen."],
};
