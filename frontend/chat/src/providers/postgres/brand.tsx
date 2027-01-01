import { siPostgresql } from "simple-icons";
import { renderSimpleIcon } from "../icons";
import type { ProviderBrand } from "../types";

const postgres: ProviderBrand = { key: "postgres", color: `#${siPostgresql.hex}`, icon: renderSimpleIcon(siPostgresql) };

export default postgres;
