import { siGrafana } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const grafana: ProviderBrand = { key: "grafana", color: `#${siGrafana.hex}`, icon: renderSimpleIcon(siGrafana) };

export default grafana;
