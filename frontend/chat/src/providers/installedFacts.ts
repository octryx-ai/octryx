// Every provider's facts. A build with OCTRYX_PROVIDERS replaces this list (scripts/providerPacks.ts).
import type { ProviderFacts } from "./types";
import bitbucket from "./bitbucket/facts";
import confluence from "./confluence/facts";
import github from "./github/facts";
import gitlab from "./gitlab/facts";
import jira from "./jira/facts";
import servicenow from "./servicenow/facts";

export const providerFacts: ProviderFacts[] = [bitbucket, confluence, github, gitlab, jira, servicenow];
