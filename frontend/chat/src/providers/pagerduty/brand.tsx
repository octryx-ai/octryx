import { siPagerduty } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const pagerduty: ProviderBrand = {
  key: "pagerduty", color: `#${siPagerduty.hex}`, icon: renderSimpleIcon(siPagerduty), automationOnly: true,
};

export default pagerduty;
