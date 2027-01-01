import { providerNames } from "../../../providers/presentation";
import type { PluginInstall, PluginStatus, SummaryLine } from "../../../features/plugins/pluginsApi";
import { formatLocaleDate, localTimeZone, text, type Locale } from "../../../i18n/index";

export const plural = (count: number, one: string, many = `${one}s`) => `${count} ${count === 1 ? one : many}`;

const CONNECTION_NAMES: Record<string, string> = { ...providerNames,
  github: "GitHub", gitlab: "GitLab", bitbucket: "Bitbucket", scm: "Git hosting",
  slack: "Slack", teams: "Microsoft Teams", email: "Email", sharepoint: "SharePoint",
};
const GERMAN_CONNECTION_NAMES: Record<string, string> = { scm: "Git-Hosting", email: "E-Mail" };

export function connectionName(kind: string, locale: Locale = "en"): string {
  const key = kind.trim().toLowerCase();
  if (locale === "de" && GERMAN_CONNECTION_NAMES[key]) return GERMAN_CONNECTION_NAMES[key];
  return CONNECTION_NAMES[key] ?? (key ? key.charAt(0).toUpperCase() + key.slice(1).replace(/[_-]+/g, " ") : "");
}

export function listWords(items: string[], locale: Locale = "en"): string {
  if (items.length <= 1) return items.join("");
  return `${items.slice(0, -1).join(", ")} ${text(locale, "and", "und")} ${items[items.length - 1]}`;
}

export function statusText(status: PluginStatus, locale: Locale = "en"): string {
  return status === "active" ? text(locale, "On", "Ein") : text(locale, "Off", "Aus");
}

const DATE = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", year: "numeric" });

export function installedText(install: Pick<PluginInstall, "installed_by_name" | "installed_at">, locale: Locale = "en"): string {
  const who = install.installed_by_name || text(locale, "Unknown person", "Unbekannte Person");
  const at = install.installed_at;
  const when = !at ? "" : locale === "de" ? formatLocaleDate(locale, at, localTimeZone(), "") : DATE.format(new Date(at));
  return when ? `${who} · ${when}` : who;
}

const strings = (value: unknown): string[] => (Array.isArray(value) ? value.map(String).filter(Boolean) : []);

/** A summary line in words; a line without known parameters keeps the server's sentence. */
export function summaryText(line: SummaryLine, locale: Locale = "en"): string {
  const params = line.params ?? {};
  const names = (value: unknown) => strings(value).map((kind) => connectionName(kind, locale));
  switch (line.key) {
    case "plugins.summary.uses": {
      const used = names(params.connections);
      const list = listWords(used, locale);
      return used.length ? text(locale, `Uses ${list} of this Workspace`, `Nutzt ${list} dieses Workspace`) : line.text;
    }
    case "plugins.summary.writes": {
      const writes = names(params.writes);
      const list = listWords(writes, locale);
      return writes.length ? text(locale, `Writes to ${list}, asks every time`, `Schreibt in ${list}, fragt jedes Mal nach`) : line.text;
    }
    case "plugins.summary.pages": {
      const pages = strings(params.pages);
      const list = listWords(pages, locale);
      const one = pages.length === 1;
      return pages.length
        ? text(locale, `Adds ${one ? "the page" : "the pages"} ${list}`, `Fügt ${one ? "die Seite" : "die Seiten"} ${list} hinzu`)
        : line.text;
    }
    case "plugins.summary.connects": {
      const hosts = strings(params.hosts);
      const list = listWords(hosts, locale);
      return hosts.length ? text(locale, `Connects to ${list}`, `Verbindet sich mit ${list}`) : line.text;
    }
    default:
      return line.text;
  }
}
