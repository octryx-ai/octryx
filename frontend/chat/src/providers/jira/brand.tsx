import { siJira } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const jira: ProviderBrand = { key: "jira", color: `#${siJira.hex}`, icon: renderSimpleIcon(siJira) };

export default jira;
