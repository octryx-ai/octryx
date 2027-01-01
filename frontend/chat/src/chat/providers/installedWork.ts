import type { ProviderWork } from "./workTypes";
import jira from "./jira/work";
import servicenow from "./servicenow/work";

export const providerWork: ProviderWork[] = [jira, servicenow];
