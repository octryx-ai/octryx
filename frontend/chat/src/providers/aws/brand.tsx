import { LineIcon } from "../LineIcon";
import type { ProviderBrand } from "../types";

const aws: ProviderBrand = {
  key: "aws",
  color: "#FF9900",
  icon: (
    <LineIcon width="1.7">
      <path d="M5 9.5 8 16l2.2-4.8L12.4 16l3-6.5" />
      <path d="M4.5 19.1c4 1.95 10.6 2.23 15 .35" />
      <path d="M18.6 18.35c.92-.08 1.5-.42 1.7-1.03.17-.5.01-1.02-.5-1.57" />
    </LineIcon>
  ),
};

export default aws;
