import { siDatadog } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const datadog: ProviderBrand = {
  key: "datadog", color: `#${siDatadog.hex}`, icon: renderSimpleIcon(siDatadog), automationOnly: true,
};

export default datadog;
