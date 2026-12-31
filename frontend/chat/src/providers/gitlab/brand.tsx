import { siGitlab } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const gitlab: ProviderBrand = { key: "gitlab", color: `#${siGitlab.hex}`, icon: renderSimpleIcon(siGitlab) };

export default gitlab;
