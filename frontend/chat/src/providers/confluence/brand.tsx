import { siConfluence } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const confluence: ProviderBrand = { key: "confluence", color: `#${siConfluence.hex}`, icon: renderSimpleIcon(siConfluence) };

export default confluence;
