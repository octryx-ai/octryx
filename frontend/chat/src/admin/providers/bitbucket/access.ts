import type { ProviderAccess } from "../../components/connections/accessFieldTypes";

const BITBUCKET_DEPLOYMENT = "bitbucket_deployment";
const BITBUCKET_MODE = "bitbucket_auth_mode";
const BITBUCKET_CLOUD_MODE = "cloud_api_token";

const isCloud = (values: Record<string, string>) =>
  (values[BITBUCKET_DEPLOYMENT] ?? "").trim().toLowerCase() === "cloud";

const BITBUCKET_CLOUD_TEXTS: Record<string, { label: string; placeholder: string }> = {
  bitbucket_url: { label: "Bitbucket URL", placeholder: "https://bitbucket.org" },
  bitbucket_username: { label: "Atlassian account email", placeholder: "e.g. you@example.com" },
  bitbucket_token: { label: "Atlassian API token (with Bitbucket scopes)", placeholder: "" },
};

const BITBUCKET_DEPLOYMENT_LABELS: Record<string, string> = { cloud: "Bitbucket Cloud", datacenter: "Server / Data Center" };

const access: ProviderAccess = {
  key: "bitbucket",
  modes: {
    cloud_api_token: ["bitbucket_username", "bitbucket_token"],
    basic: ["bitbucket_username", "bitbucket_password"],
    bearer_pat: ["bitbucket_token"],
    oidc_client_credentials: ["bitbucket_oidc_client_id", "bitbucket_oidc_client_secret"],
  },
  reserved: (key) => key.includes("_oidc_"),
  modePrefix: { mode: "oidc_client_credentials", prefix: "bitbucket_oidc_" },
  deploymentMode(values) {
    const fixed = isCloud(values);
    return { field: BITBUCKET_MODE, fixed, mode: fixed ? BITBUCKET_CLOUD_MODE : values[BITBUCKET_MODE] ?? "" };
  },
  fieldText: (key, values) => isCloud(values) && Object.hasOwn(BITBUCKET_CLOUD_TEXTS, key) ? BITBUCKET_CLOUD_TEXTS[key] : undefined,
  optionLabel: (key, option) => key === BITBUCKET_DEPLOYMENT && Object.hasOwn(BITBUCKET_DEPLOYMENT_LABELS, option)
    ? BITBUCKET_DEPLOYMENT_LABELS[option] : null,
  options: (key, values, options) => key === BITBUCKET_MODE && !isCloud(values)
    ? options.filter((option) => option !== BITBUCKET_CLOUD_MODE) : options,
  changed(key, next) {
    if (key !== BITBUCKET_DEPLOYMENT) return;
    const mode = next[BITBUCKET_MODE] ?? "";
    if (isCloud(next) ? mode && mode !== BITBUCKET_CLOUD_MODE : mode === BITBUCKET_CLOUD_MODE) next[BITBUCKET_MODE] = "";
  },
};
export default access;
