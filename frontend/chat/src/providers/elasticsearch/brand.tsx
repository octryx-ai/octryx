import { siElasticsearch } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const elasticsearch: ProviderBrand = {
  key: "elasticsearch", color: `#${siElasticsearch.hex}`, icon: renderSimpleIcon(siElasticsearch),
};

export default elasticsearch;
