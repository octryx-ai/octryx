import type { ProviderFacts } from "../types";

const gitlab: ProviderFacts = {
  key: "gitlab",
  accounts: [{ platform: "gitlab", description: "Your GitLab username.", german: "Ihr GitLab-Benutzername." }],
  untimestampedHost: { name: "GitLab", position: 2 },
};

export default gitlab;
