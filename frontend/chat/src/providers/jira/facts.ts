import { presentation } from "./presentation";
import { intake } from "./intakeRules";
import { ATLASSIAN_ACCOUNT } from "../atlassian/account";
import type { ProviderFacts } from "../types";

const jira: ProviderFacts = {
  intake,
  identity: { unknownAccount: "unknown_jira_account", cloud: "Jira Cloud", triage: "jira-intake-triage" },
  issue: { project: "jira_project", url: "jira_url", label: "jira_label", projects: "jira_allowed_projects",
    ticketTool: /^(get_jira_ticket|jira_.*)$/, httpError: /^jira_http_(\d{3})$/ },
  searchProgress: "Searching relevant Jira tickets…",
  analysisLabelError: ["Enter one Jira label without spaces or commas (at most 64 characters).",
    "Bitte ein Jira-Label ohne Leerzeichen und Kommas eingeben (höchstens 64 Zeichen)."],
  writeback: {
    label: { en: "Jira write-back", de: "Zurückschreiben nach Jira" },
    adminDe: "Rückschreiben nach Jira",
    purpose: {
      en: "What Work writes back to Jira when an item changes state.",
      de: "Was nach Jira zurückgeschrieben wird, wenn ein Vorgang den Status wechselt.",
    },
    choose: { en: "to see its Jira write-back", de: "um sein Zurückschreiben nach Jira zu sehen" },
    keywords: { en: ["status", "transitions", "update tickets"], de: ["Status", "Übergänge", "Tickets aktualisieren", "Jira-Rückmeldung"] },
  },
  key: "jira", presentation,
  accounts: [ATLASSIAN_ACCOUNT, {
    platform: "jira_server", verifiable: true,
    description: "Your Jira Server username.", german: "Ihr Benutzername auf dem Jira Server.",
  }],
  polledSource: { source: "jira_change", queryLabel: "Which issues (JQL)" },
};

export default jira;
