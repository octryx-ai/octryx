import type { ProviderUi } from "../types";
import { LimitFields } from "./Fields";

const bitbucket: ProviderUi = { key: "bitbucket", limitKeys: ["bitbucket_allowed_repos"], LimitFields };

export default bitbucket;
