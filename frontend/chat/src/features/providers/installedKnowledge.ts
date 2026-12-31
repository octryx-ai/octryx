import type { ProviderKnowledge } from "./knowledgeTypes";
import confluence from "./confluence/knowledge";
import jira from "./jira/knowledge";
import servicenow from "./servicenow/knowledge";
import git_repository from "./git_repository/knowledge";
import kubernetes from "./kubernetes/knowledge";
import custom_rest from "./custom_rest/knowledge";

export const providerKnowledge: ProviderKnowledge[] = [confluence, jira, servicenow, git_repository, kubernetes, custom_rest];
