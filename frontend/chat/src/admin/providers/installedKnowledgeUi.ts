import type { ProviderKnowledgeUi } from "../../features/providers/knowledgeTypes";
import confluence from "./confluence/knowledgeUi";
import jira from "./jira/knowledgeUi";
import servicenow from "./servicenow/knowledgeUi";
import git_repository from "./git_repository/knowledgeUi";
import kubernetes from "./kubernetes/knowledgeUi";
import custom_rest from "./custom_rest/knowledgeUi";

export const providerKnowledgeUis: ProviderKnowledgeUi[] = [confluence, jira, servicenow, git_repository, kubernetes, custom_rest];
