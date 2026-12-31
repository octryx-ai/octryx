import { ServiceNowConnectorSetupFields } from "../../components/connectorsTab/ServiceNowConnectorSetupFields";
import type { ProviderUi } from "../types";
import { SignInFields } from "./Fields";

const servicenow: ProviderUi = { key: "servicenow", SetupFields: ServiceNowConnectorSetupFields, SignInFields };

export default servicenow;
