import { siJenkins } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const jenkins: ProviderBrand = { key: "jenkins", color: `#${siJenkins.hex}`, icon: renderSimpleIcon(siJenkins) };

export default jenkins;
