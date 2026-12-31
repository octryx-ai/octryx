import type { ProviderLimits } from "../limitTypes";
import { splitLines, stringifyStrings } from "../limitTypes";

const limits: ProviderLimits = { key: "jira", label: "Jira", fields: {
  jira_allowed_projects: { draftKey: "issueProjects", format: stringifyStrings, parse: (value) => splitLines(value).map((item) => item.toUpperCase()) },
} };

export default limits;
