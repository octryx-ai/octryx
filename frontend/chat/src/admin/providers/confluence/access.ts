import type { ProviderAccess } from "../../components/connections/accessFieldTypes";

const access: ProviderAccess = {
  key: "confluence",
  modes: {
    cloud_api_token: ["confluence_username", "confluence_token"],
    basic: ["confluence_username", "confluence_password"],
    bearer_pat: ["confluence_token"],
    oidc_client_credentials: ["confluence_oidc_client_id", "confluence_oidc_client_secret"],
  },
  reserved: (key) => key.includes("_oidc_"),
  modePrefix: { mode: "oidc_client_credentials", prefix: "confluence_oidc_" },
};
export default access;
