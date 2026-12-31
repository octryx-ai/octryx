import { presentation } from "./presentation";
import { ATLASSIAN_ACCOUNT } from "../atlassian/account";
import type { ProviderFacts } from "../types";

const confluence: ProviderFacts = { key: "confluence", presentation, searchProgress: "Searching relevant Confluence pages…", accounts: [ATLASSIAN_ACCOUNT] };

export default confluence;
