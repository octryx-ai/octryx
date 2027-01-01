import { LineIcon } from "../LineIcon";
import type { ProviderBrand } from "../types";

const sharepoint: ProviderBrand = {
  key: "sharepoint",
  color: "#0A66C2",
  icon: (
    <LineIcon>
      <circle cx="8" cy="12" r="4.75" />
      <rect x="12" y="5.5" width="7.5" height="13" rx="1.8" />
      <path d="M6.1 13.6c.72.73 1.66 1.1 2.82 1.1 1.36 0 2.48-.63 3.35-1.88" />
      <path d="M10.9 9.2c-.58-.72-1.42-1.08-2.52-1.08-1.2 0-2.2.45-2.98 1.35" />
    </LineIcon>
  ),
};

export default sharepoint;
