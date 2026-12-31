// Which installed connectors an admin page needs before it offers something.
import type { InstalledConnectors } from "../../features/connectors/installedConnectors";

export const GIT_CONNECTION_TYPES = ["bitbucket", "github", "gitlab", "azure_devops"];
export const REVIEW_BOT_HOSTS = ["github", "gitlab", "bitbucket"];
export const GIT_SOURCE_KIND = "git_repository";

export type Installed = Pick<InstalledConnectors, "status" | "native">;

export function isInstalled(installed: Installed, key: string): boolean {
  return installed.status === "ready" && installed.native.some((entry) => entry.key === key);
}

export function anyInstalled(installed: Installed, keys: readonly string[]): boolean {
  return keys.some((key) => isInstalled(installed, key));
}

export function isKnownAbsent(installed: Installed, key: string): boolean {
  return installed.status === "ready" && !isInstalled(installed, key);
}
