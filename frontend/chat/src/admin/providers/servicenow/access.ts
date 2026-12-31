import type { ProviderAccess } from "../../components/connections/accessFieldTypes";

const scriptedFields = new Set([
  "servicenow_incidents_path", "servicenow_changes_path", "servicenow_journal_path", "servicenow_page_size",
]);

const access: ProviderAccess = {
  key: "servicenow",
  modes: {
    bearer_token: ["servicenow_token"],
    basic: ["servicenow_username", "servicenow_password"],
    oauth_password: [
      "servicenow_token_url", "servicenow_client_id", "servicenow_client_secret", "servicenow_username",
      "servicenow_password", "servicenow_oauth_scope",
    ],
    oidc_client_credentials: [
      "servicenow_token_url", "servicenow_client_id", "servicenow_client_secret", "servicenow_oauth_scope",
      "servicenow_oidc_audience", "servicenow_oidc_client_auth",
    ],
  },
  reserved: (key) => key.includes("_oidc_"),
  visible: (key, values) => !scriptedFields.has(key) || values.servicenow_api_style === "scripted",
};
export default access;
