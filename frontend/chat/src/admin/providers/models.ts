import { providerModels } from "./installedModels";
import type { ProviderModel } from "./types";

/** The model of an installed provider pack; undefined when this build has none for the key. */
export function providerModel(key: string): ProviderModel | undefined {
  return providerModels.find((model) => model.key === key);
}
