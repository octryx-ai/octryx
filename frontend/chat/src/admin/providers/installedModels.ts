// Every provider model. A build with OCTRYX_PROVIDERS replaces this list (scripts/providerPacks.ts).
import type { ProviderModel } from "./types";
import confluence from "./confluence/model";
import github from "./github/model";
import jira from "./jira/model";
import servicenow from "./servicenow/model";

export const providerModels: ProviderModel[] = [confluence, github, jira, servicenow];
