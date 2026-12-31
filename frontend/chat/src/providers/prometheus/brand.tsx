import { siPrometheus } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const prometheus: ProviderBrand = { key: "prometheus", color: `#${siPrometheus.hex}`, icon: renderSimpleIcon(siPrometheus) };

export default prometheus;
