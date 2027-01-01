import type { OidcFieldNames } from "../../components/connectorsTab/oidcClientCredentialsModel";

export const SERVICENOW_OIDC_FIELDS: OidcFieldNames = {
  tokenUrl: "servicenow_token_url",
  clientId: "servicenow_client_id",
  clientSecret: "servicenow_client_secret",
  scope: "servicenow_oauth_scope",
  audience: "servicenow_oidc_audience",
  clientAuth: "servicenow_oidc_client_auth",
};
