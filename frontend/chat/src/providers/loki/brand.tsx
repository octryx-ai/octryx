import { renderBrandImageIcon } from "../icons";
import type { ProviderBrand } from "../types";

const logo = new URL("../../assets/loki-logo.png", import.meta.url).href;

const loki: ProviderBrand = { key: "loki", color: "rgba(255, 255, 255, 0.08)", icon: renderBrandImageIcon(logo, "Loki") };

export default loki;
