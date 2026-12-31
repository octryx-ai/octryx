// Whether a surface that needs one connector may show it. Unknown (loading or failed) is never "installed".
import type { InstalledConnectors } from "./installedConnectors";

const NO_KEYS: readonly string[] = Object.freeze([]);

export function installedKeys(installed: InstalledConnectors): readonly string[] {
  return installed.status === "ready" ? installed.native.map((entry) => entry.key) : NO_KEYS;
}

export function hasConnector(installed: InstalledConnectors, key: string): boolean {
  return installedKeys(installed).includes(key);
}

export function hasAnyConnector(installed: InstalledConnectors, keys: readonly string[]): boolean {
  return installedKeys(installed).some((key) => keys.includes(key));
}

export function lacksConnector(installed: InstalledConnectors, key: string): boolean {
  return installed.status === "ready" && !hasConnector(installed, key);
}
