import { ATLASSIAN_ACCOUNT } from "../atlassian/account";
import type { ProviderFacts } from "../types";

const bitbucket: ProviderFacts = {
  key: "bitbucket",
  accounts: [ATLASSIAN_ACCOUNT, {
    platform: "bitbucket_server", verifiable: true,
    description: "Your Bitbucket Server username.", german: "Ihr Benutzername auf dem Bitbucket Server.",
  }],
  untimestampedHost: { name: "Bitbucket", position: 3 },
};

export default bitbucket;
