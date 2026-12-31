import { JiraWhat, AutomationLabels, FieldMap, PendingPreview } from "./Intake";
import { SendConfirmation } from "./SendConfirmation";
import { askReporter } from "./askReporter";
import type { ProviderWork } from "../workTypes";
import { WorkJiraWriteback } from "./WorkJiraWriteback";
import { WorkItemJiraSource } from "./WorkItemJiraSource";

import { JiraAutomation } from "./JiraAutomation";

const work: ProviderWork = {
  intake: { What: JiraWhat, Labels: AutomationLabels, Fields: FieldMap, Preview: PendingPreview },
  key: "jira", Source: WorkItemJiraSource, Automation: JiraAutomation, Writeback: WorkJiraWriteback,
  reporter: { ask: askReporter, Confirmation: SendConfirmation },
};

export default work;
