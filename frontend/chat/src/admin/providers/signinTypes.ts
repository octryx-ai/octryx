export type AtlassianProduct = "confluence" | "jira";
export type AtlassianAuthMode = "cloud_api_token" | "basic" | "bearer_pat" | "oidc_client_credentials";

export type Signin = {
  key: AtlassianProduct;
  label: string;
  wiki: boolean;
  fields: Record<AtlassianAuthMode, { principal: string | null; secret: string }>;
};
