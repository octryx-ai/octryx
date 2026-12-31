import { siGooglecloud } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const gcp: ProviderBrand = { key: "gcp", color: `#${siGooglecloud.hex}`, icon: renderSimpleIcon(siGooglecloud) };

export default gcp;
