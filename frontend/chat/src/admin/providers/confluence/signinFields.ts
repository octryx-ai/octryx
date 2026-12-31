import type { Signin } from "../signinTypes";

export default {
  key: "confluence",
  label: "Confluence",
  wiki: true,
  fields: {
    cloud_api_token: {
      principal: "confluence_username",
      secret: "confluence_token",
    },
    basic: { principal: "confluence_username", secret: "confluence_password" },
    bearer_pat: { principal: null, secret: "confluence_token" },
    oidc_client_credentials: { principal: "confluence_oidc_client_id", secret: "confluence_oidc_client_secret" },
  },
} satisfies Signin;
