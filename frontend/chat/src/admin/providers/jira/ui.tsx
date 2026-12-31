import { JiraConnectorSetupFields } from "../../components/connectorsTab/JiraConnectorSetupFields";
import type { ProviderUi } from "../types";
import { SignInFields, LimitFields } from "./Fields";

const jira: ProviderUi = { key: "jira", SetupFields: JiraConnectorSetupFields, SignInFields, limitKeys: ["jira_allowed_projects"], LimitFields };

export default jira;
