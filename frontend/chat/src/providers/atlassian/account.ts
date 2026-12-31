// The one cloud account the Atlassian products share. Only their packs import it.
import type { AccountPlatform } from "../types";

export const ATLASSIAN_ACCOUNT: AccountPlatform = {
  platform: "atlassian",
  verifiable: true,
  findByEmail: true,
  description: "Your Atlassian account by its account id.",
  german: "Ihr Atlassian-Konto über seine Konto-ID.",
};
