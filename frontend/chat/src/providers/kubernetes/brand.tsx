import { siKubernetes } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const kubernetes: ProviderBrand = { key: "kubernetes", color: `#${siKubernetes.hex}`, icon: renderSimpleIcon(siKubernetes) };

export default kubernetes;
