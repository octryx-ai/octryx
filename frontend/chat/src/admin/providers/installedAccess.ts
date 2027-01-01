import type { ProviderAccess } from "../components/connections/accessFieldTypes";
import bitbucket from "./bitbucket/access";
import confluence from "./confluence/access";
import jira from "./jira/access";
import servicenow from "./servicenow/access";

export const providerAccess: ProviderAccess[] = [bitbucket, confluence, jira, servicenow];
