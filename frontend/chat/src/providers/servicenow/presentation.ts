import type { Presentation } from "../presentationTypes";

export const presentation: Presentation = {
  connectionErrors: {
    servicenow_connection_not_configured: "The ServiceNow connection is not set up completely.",
    servicenow_endpoint_not_configured: "The ServiceNow table to read is not set up.",
    servicenow_assignment_groups_not_allowed: "The assignment groups are outside what this workspace may read.",
  },
  taskNames: {
    secure_work_servicenow_sync: ["ServiceNow intake sync", "ServiceNow-Aufnahme abgleichen"],
  },
  families: {
    servicenow: { label: "ServiceNow", slot: 3, icon: "m2 7 10-5 10 5-10 5Z M2 12l10 5 10-5 M2 17l10 5 10-5" },
  },
  sourceSettings: {
    servicenow: { field: "table", label: "ServiceNow table", labelDe: "ServiceNow-Tabelle", placeholder: "incident" },
  },
  oauthHints: {
    oauth_invalid_client:
      "ServiceNow refused the OAuth client. Check the client id and the client secret of the OAuth application.",
    oauth_invalid_grant:
      "ServiceNow refused the username or password of the integration user. Check both; the account may also be locked.",
    oauth_unauthorized_client:
      "The OAuth client may not use the password grant. Allow it for the OAuth application in ServiceNow.",
  },
  oauthHintsDe: {
    oauth_invalid_client:
      "ServiceNow hat den OAuth-Client abgelehnt. Prüfen Sie Client-ID und Client-Secret der OAuth-Anwendung.",
    oauth_invalid_grant:
      "ServiceNow hat Benutzername oder Passwort des Integrationsbenutzers abgelehnt. Prüfen Sie beides; das Konto kann auch gesperrt sein.",
    oauth_unauthorized_client:
      "Der OAuth-Client darf den Password-Grant nicht verwenden. Erlauben Sie ihn für die OAuth-Anwendung in ServiceNow.",
  },
  catalog: ["ServiceNow instance URL plus an explicit authentication mode (OpenID Connect / OAuth client credentials, OAuth with username and password, bearer token or username and password) and the endpoint style (Table API or the instance's Scripted REST API) for incidents, changes and CMDB lookups.", "Störungen, Änderungen und CMDB-Einträge über die Table API oder eine eigene REST-API der Instanz abrufen. Anmeldemethode festlegen."],
};
