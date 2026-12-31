import type { ProviderAccess } from "../../components/connections/accessFieldTypes";

const access: ProviderAccess = {
  key: "jira",
  modes: {
    cloud_api_token: ["jira_email", "jira_token"],
    basic: ["jira_username", "jira_password"],
    bearer_pat: ["jira_token"],
    oidc_client_credentials: ["jira_oidc_client_id", "jira_oidc_client_secret"],
  },
  reserved: (key) => key.includes("_oidc_"),
  modePrefix: { mode: "oidc_client_credentials", prefix: "jira_oidc_" },
};
export default access;
