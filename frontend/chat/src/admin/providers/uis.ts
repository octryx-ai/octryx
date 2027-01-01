import { providerUis } from "./installedUi";
import type { ProviderUi } from "./types";

/** The admin forms of an installed provider pack; undefined when this build has none for the key. */
export function providerUi(key: string): ProviderUi | undefined {
  return providerUis.find((ui) => ui.key === key);
}
