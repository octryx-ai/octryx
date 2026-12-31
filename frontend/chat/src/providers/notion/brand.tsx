import { siNotion } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const notion: ProviderBrand = { key: "notion", color: `#${siNotion.hex}`, icon: renderSimpleIcon(siNotion) };

export default notion;
