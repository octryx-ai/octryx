import { LineIcon } from "../LineIcon";
import type { ProviderBrand } from "../types";

const servicenow: ProviderBrand = {
  key: "servicenow",
  color: "#81B441",
  icon: (
    <LineIcon>
      <circle cx="12" cy="12" r="8" />
      <path d="M9 9.5c0-1 1-1.8 2.2-1.8 1.8 0 3 1.2 3 2.7 0 2.3-2.7 2.5-2.7 4.3" />
      <circle cx="11.5" cy="17.5" r="0.8" fill="currentColor" stroke="none" />
    </LineIcon>
  ),
};

export default servicenow;
