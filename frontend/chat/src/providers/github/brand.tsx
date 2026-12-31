import { siGithub } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const github: ProviderBrand = { key: "github", color: `#${siGithub.hex}`, icon: renderSimpleIcon(siGithub) };

export default github;
