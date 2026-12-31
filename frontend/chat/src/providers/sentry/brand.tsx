import { siSentry } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const sentry: ProviderBrand = {
  key: "sentry", color: `#${siSentry.hex}`, icon: renderSimpleIcon(siSentry), automationOnly: true,
};

export default sentry;
