import type { Signin } from "../signinTypes";

export default {
  key: "jira",
  label: "Jira",
  wiki: false,
  fields: {
    cloud_api_token: { principal: "jira_email", secret: "jira_token" },
    basic: { principal: "jira_username", secret: "jira_password" },
    bearer_pat: { principal: null, secret: "jira_token" },
    oidc_client_credentials: { principal: "jira_oidc_client_id", secret: "jira_oidc_client_secret" },
  },
} satisfies Signin;
