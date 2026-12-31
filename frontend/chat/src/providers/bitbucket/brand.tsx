import { siBitbucket } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const bitbucket: ProviderBrand = { key: "bitbucket", color: `#${siBitbucket.hex}`, icon: renderSimpleIcon(siBitbucket) };

export default bitbucket;
