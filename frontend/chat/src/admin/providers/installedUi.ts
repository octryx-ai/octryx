// Every provider's admin forms. A build with OCTRYX_PROVIDERS replaces this list (scripts/providerPacks.ts).
import type { ProviderUi } from "./types";
import bitbucket from "./bitbucket/ui";
import confluence from "./confluence/ui";
import github from "./github/ui";
import jira from "./jira/ui";
import servicenow from "./servicenow/ui";

export const providerUis: ProviderUi[] = [bitbucket, confluence, github, jira, servicenow];
