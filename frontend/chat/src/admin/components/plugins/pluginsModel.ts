import type {
  AvailablePlugin,
  AvailableViewer,
  ImageEntry,
  ImageOutcome,
  ImageReport,
  PluginConflict,
  PluginContribution,
  PluginInstall,
  PluginPermissions,
  PluginScope,
  PluginUi,
} from "../../../features/plugins/pluginsApi";

// The presentation model of the Plugins pages (plugins contract §6): a plugin of the image as a row with its switch,
// what it brings in words, how a refusal reads, and what the last start did with the image's folder. Pure, so the
// unit tests cover it without a browser.

import { text as t, type Locale } from "../../../i18n/index";
import { listWords, plural, summaryText } from "./pluginWords";

type Words = [english: string, german: string];

// ---- a plugin of the image as a row ------------------------------------------------------------------------------

export type AvailableRow = {
  key: string;
  name: string;
  meta: string;
  description: string;
  lines: string[];
  // Missing from the image at the last start: greyed, never switchable.
  missing: boolean;
  // The switch, or only "On" / "Off" as text (members, greyed rows).
  switchable: boolean;
  on: boolean;
  // Opens the install's detail (contributions, settings, pages).
  canOpen: boolean;
  needsSettings: boolean;
};

export const MAX_SUMMARY_LINES = 5;

/** The row of one image plugin for the viewer of a Workspace's list. */
export function availableRow(
  item: AvailablePlugin, viewer: Pick<AvailableViewer, "can_activate"> | null, locale: Locale = "en",
): AvailableRow {
  const missing = !item.in_image;
  const on = item.active && !missing;
  return {
    key: item.plugin,
    name: item.name,
    meta: [item.version, item.publisher].filter(Boolean).join(" · "),
    description: item.description,
    lines: (item.summary ?? []).slice(0, MAX_SUMMARY_LINES).map((line) => summaryText(line, locale)).filter(Boolean),
    missing,
    switchable: !missing && Boolean(viewer?.can_activate),
    on,
    canOpen: on && Boolean(item.install_id),
    needsSettings: on && item.needs_settings,
  };
}

/** The row after a switch call answered: on or off as the install says, and its install id. */
export function afterSwitch(item: AvailablePlugin, install: Pick<PluginInstall, "id" | "status">): AvailablePlugin {
  return { ...item, active: install.status === "active", install_id: install.id };
}

/** Admin › Plugins: in how many Workspaces the plugin is on now (`active_workspaces`, live). */
export function activeWorkspacesText(count: number | undefined, locale: Locale = "en"): string {
  if (count === undefined) return "";
  return count
    ? t(locale, `On in ${plural(count, "Workspace")}`, `Ein in ${plural(count, "Workspace")}`)
    : t(locale, "Not on in any Workspace", "In keinem Workspace eingeschaltet");
}

/** The empty list: how a plugin gets here (the folder only when the viewer may see it). */
export function emptyText(folder: string | null, locale: Locale = "en"): string {
  const path = folder ? ` (${folder})` : "";
  return t(locale,
    `No plugins yet. An administrator adds a plugin by putting it into the image's plugin folder${path}; it then appears here.`,
    `Noch keine Plugins. Die Administration fügt ein Plugin hinzu, indem sie es in den Plugin-Ordner des Images${path} legt; danach erscheint es hier.`);
}

export function scopeText(scope: PluginScope, locale: Locale = "en"): string {
  return scope === "platform" ? t(locale, "Whole platform", "Ganze Plattform") : t(locale, "This Workspace", "Dieser Workspace");
}

// ---- the detail of an install ------------------------------------------------------------------------------------

const KIND_WORDS: Record<PluginContribution["kind"], Words> = {
  skill: ["skill", "Skill"], workflow: ["workflow", "Workflow"], role: ["role", "Rolle"],
  function: ["function", "Funktion"], mcp_server: ["MCP server", "MCP-Server"],
};

export const kindLabel = (kind: PluginContribution["kind"], locale: Locale = "en") => {
  const word = t(locale, ...KIND_WORDS[kind]);
  return word.charAt(0).toUpperCase() + word.slice(1);
};

/** A function by its name: one the plugin brings, else its key in words ("work_items" → "Work items"). */
export function functionLabel(key: string, permissions: Pick<PluginPermissions, "functions">): string {
  const brought = (permissions.functions ?? []).find((fn) => fn.key === key);
  if (brought) return brought.name;
  const words = key.replace(/[_-]+/g, " ").trim();
  return words ? words.charAt(0).toUpperCase() + words.slice(1) : key;
}

/** What a contribution is called: the name the package gave it (roles, functions, workflows), else its key. */
export function contributionName(item: Pick<PluginContribution, "kind" | "key">, permissions: PluginPermissions): string {
  if (item.kind === "role") return (permissions.roles ?? []).find((role) => role.key === item.key)?.name ?? item.key;
  if (item.kind === "function") return functionLabel(item.key, permissions);
  if (item.kind === "workflow") return (permissions.workflows ?? []).find((flow) => flow.key === item.key)?.name ?? item.key;
  return item.key;
}

const AREA_WORDS: Record<string, Words> = { work: ["Work", "Arbeit"], knowledge: ["Knowledge", "Wissen"],
  operations: ["Operations", "Betrieb"], admin: ["Admin", "Admin"], workspace: ["Workspace overview", "Workspace-Übersicht"],
  work_item: ["Work item", "Arbeitselement"], run: ["Run", "Lauf"], repository: ["Repository", "Repository"] };

/** The pages, tiles and tabs a plugin brings, as "Releases" + "Page in Work" lines (empty when it brings none). */
export function uiContents(ui: PluginUi | null | undefined, locale: Locale = "en"): { title: string; where: string }[] {
  if (!ui) return [];
  const where = (slot: { where?: string | null }, kind: string) => {
    const words = slot.where ? AREA_WORDS[slot.where] : undefined;
    const area = words ? t(locale, ...words) : slot.where ?? "";
    if (!area) return kind;
    return t(locale, `${kind} in ${area}`, `${kind} in „${area}“`);
  };
  return [
    ...(ui.pages ?? []).map((slot) => ({ title: slot.title, where: where(slot, t(locale, "Page", "Seite")) })),
    ...(ui.tiles ?? []).map((slot) => ({ title: slot.title, where: where(slot, t(locale, "Tile", "Kachel")) })),
    ...(ui.tabs ?? []).map((slot) => ({ title: slot.title, where: where(slot, "Tab") })),
    ...(ui.phone ?? []).map((slot) => ({ title: slot.title, where: t(locale, "Page on the phone", "Seite auf dem Telefon") })),
  ];
}

// ---- refusals ----------------------------------------------------------------------------------------------------

const CONFLICT_TITLES: Record<string, Words> = {
  plugin_already_installed: ["Already installed here", "Hier bereits installiert"],
  skill_name_taken: ["Skill name taken", "Skill-Name vergeben"],
  plugin_version_differs: ["Installed elsewhere in another version", "Anderswo in anderer Version installiert"],
  workflow_key_taken: ["Workflow already exists", "Workflow besteht bereits"],
  role_key_taken: ["Role already exists", "Rolle besteht bereits"],
  function_key_taken: ["Function already exists", "Funktion besteht bereits"],
  role_function_unknown: ["Role needs unknown functions", "Rolle benötigt unbekannte Funktionen"],
  mcp_server_name_taken: ["MCP server name taken", "Name des MCP-Servers vergeben"],
  skill_draft_open: ["Open draft of a skill", "Offener Entwurf eines Skills"],
};

/** A conflict in words: a short title and the server's sentence. */
export function conflictText(conflict: PluginConflict, locale: Locale = "en"): { title: string; message: string } {
  const words: Words = CONFLICT_TITLES[conflict.code] ?? ["Conflict", "Konflikt"];
  return { title: t(locale, ...words), message: conflict.message };
}

/** 409 plugin_not_installable on switching on, in one sentence that names what is in the way. */
export function notInstallableText(conflicts: Pick<PluginConflict, "kind" | "key">[], locale: Locale = "en"): string {
  const named = conflicts.filter((item) => item.key).map((item) => {
    const words: Words = (KIND_WORDS as Record<string, Words>)[item.kind] ?? ["plugin", "Plugin"];
    const [english, german] = words;
    return t(locale, `the ${english} ${item.key}`, `${german} ${item.key}`);
  });
  const list = listWords(named, locale);
  return named.length
    ? t(locale, `Not switched on: this Workspace already has ${list}, which the plugin would bring too.`,
      `Nicht eingeschaltet: Dieser Workspace enthält bereits ${list}; das Plugin würde dasselbe mitbringen.`)
    : t(locale, "Not switched on: something the plugin brings already exists in this Workspace.",
      "Nicht eingeschaltet: Etwas, das das Plugin mitbringt, besteht in diesem Workspace bereits.");
}

const isRecord = (value: unknown): value is Record<string, unknown> => Boolean(value) && typeof value === "object" && !Array.isArray(value);

export type PluginErrorView = { kind: "forbidden" | "message"; text: string };

/** A refusal from the plugin routes in words (contract §6); other errors keep the server's sentence. */
export function pluginErrorView(error: unknown, locale: Locale = "en"): PluginErrorView {
  const value = isRecord(error) ? error : {};
  const detail = isRecord(value.detail) ? value.detail : {};
  const code = typeof value.code === "string" ? value.code : typeof detail.code === "string" ? detail.code : "";
  const status = typeof value.status === "number" ? value.status : 0;
  const message = typeof detail.message === "string" && detail.message
    ? detail.message
    : error instanceof Error && error.message ? error.message : "";
  if (code === "plugin_not_installable") {
    const conflicts = (Array.isArray(detail.conflicts) ? detail.conflicts : []).filter(isRecord) as PluginConflict[];
    return { kind: "message", text: notInstallableText(conflicts, locale) };
  }
  if (code === "plugin_not_available") {
    return { kind: "message", text: t(locale, "This plugin is no longer in the Octryx image.", "Dieses Plugin ist nicht mehr im Octryx-Image enthalten.") };
  }
  if (code === "plugin_not_active") {
    return { kind: "message", text: t(locale, "This plugin was never switched on in this Workspace.", "Dieses Plugin wurde in diesem Workspace nie eingeschaltet.") };
  }
  if (status === 403) {
    return { kind: "forbidden", text: message || t(locale, "Only a Workspace admin or owner switches plugins here.",
      "Nur Administratoren und Besitzer des Workspace schalten hier Plugins.") };
  }
  return { kind: "message", text: message || t(locale, "The request failed.", "Die Anfrage ist fehlgeschlagen.") };
}

// ---- the image folder's last start -------------------------------------------------------------------------------

const OUTCOME_WORDS: Record<ImageOutcome, Words> = {
  available: ["new and available", "neu und verfügbar"],
  upgraded: ["upgraded", "aktualisiert"],
  unchanged: ["unchanged", "unverändert"],
  enabled: ["back in the image and switched on again", "wieder im Image und wieder eingeschaltet"],
  disabled: ["no longer in the image and switched off", "nicht mehr im Image und ausgeschaltet"],
  failed: ["failed", "fehlgeschlagen"],
};
const OUTCOME_ORDER: ImageOutcome[] = ["available", "upgraded", "enabled", "unchanged", "disabled", "failed"];

/** One outcome in words ("taken over from an earlier upload"); an unknown outcome keeps its word. */
export function outcomeText(outcome: string, locale: Locale = "en"): string {
  const words = OUTCOME_WORDS[outcome as ImageOutcome];
  return words ? t(locale, ...words) : outcome.replace(/_/g, " ");
}

const RULES: Record<string, Words> = {
  script: ["Executable script", "Ausführbares Skript"],
  shell_injection: ["Shell command in the text", "Shell-Befehl im Text"],
  execution_frontmatter: ["Execution settings in the frontmatter", "Ausführungseinstellungen im Frontmatter"],
  network: ["Network access", "Netzwerkzugriff"],
  changing_command: ["Command that changes systems", "Befehl, der Systeme ändert"],
  secret: ["Secret in the files", "Geheimnis in den Dateien"],
  mcp_local_process: ["Local MCP process", "Lokaler MCP-Prozess"],
  mcp_image_tag: ["MCP image without digest", "MCP-Image ohne Digest"],
  mcp_credential_passthrough: ["MCP credential passed through", "MCP-Zugangsdaten werden durchgereicht"],
  mcp_outbound: ["MCP outbound connection", "Ausgehende MCP-Verbindung"],
};

const ruleText = (rule: string, locale: Locale) => {
  if (RULES[rule]) return t(locale, ...RULES[rule]);
  return rule ? rule.charAt(0).toUpperCase() + rule.slice(1).replace(/_/g, " ") : t(locale, "Finding", "Befund");
};

const INSTALL_FAILED: Words = ["The install failed", "Die Installation ist fehlgeschlagen"];
const IMAGE_CODES: Record<string, Words> = {
  plugin_package_invalid: ["The package is not valid", "Das Paket ist ungültig"],
  plugin_duplicate_in_image: ["The plugin is in the folder more than once", "Das Plugin liegt mehrfach im Ordner"],
  plugin_not_installable: ["It conflicts with what is installed", "Es steht im Konflikt mit bereits Installiertem"],
  plugin_installed_by_hand: ["It is installed for the platform by upload", "Es ist per Upload für die Plattform installiert"],
  plugin_install_failed: INSTALL_FAILED,
};

export type ImageFailure = { key: string; title: string; detail: string; reason: string; message: string; items: string[] };
export type ImageReportView = {
  folder: string; started: string | null; counts: string; failed: ImageFailure[];
  // What to say instead of counts: no folder in the image, or an empty folder; null when there are entries.
  emptyText: string | null;
};

function failureItems(entry: ImageEntry, locale: Locale): string[] {
  return [
    ...(entry.issues ?? []).map((issue) => (issue.path ? `${issue.message} (${issue.path})` : issue.message)),
    ...(entry.conflicts ?? []).map((conflict) => {
      const text = conflictText(conflict, locale);
      return `${text.title}: ${text.message}`;
    }),
    ...(entry.blocking_findings ?? []).map((finding) => `${finding.skill ? `Skill ${finding.skill}: ` : ""}${ruleText(finding.rule, locale)}. ${finding.message}`),
  ];
}

/** The image folder's last start in words: counts per outcome, and every failed entry with its reason. */
export function imageReportView(report: ImageReport, locale: Locale = "en"): ImageReportView {
  const entries = report.entries ?? [];
  const known = new Set<string>(OUTCOME_ORDER);
  const order = [...OUTCOME_ORDER, ...new Set(entries.map((entry) => entry.outcome).filter((outcome) => !known.has(outcome)))];
  const counts = order.map((outcome) => ({ outcome, n: entries.filter((entry) => entry.outcome === outcome).length }))
    .filter((item) => item.n > 0)
    .map((item) => `${plural(item.n, t(locale, "plugin", "Plugin"))} ${outcomeText(item.outcome, locale)}`)
    .join(" · ");
  const same = (a: string, b: string) => a.replace(/\.$/, "").trim().toLowerCase() === b.replace(/\.$/, "").trim().toLowerCase();
  const failed = entries.filter((entry) => entry.outcome === "failed").map((entry, index) => {
    const words = (entry.code && IMAGE_CODES[entry.code]) || INSTALL_FAILED;
    const reason = t(locale, ...words);
    return {
      key: `${entry.entry}-${index}`,
      title: entry.entry,
      detail: [entry.plugin, entry.version].filter(Boolean).join(" "),
      reason,
      // The sentence, unless it only repeats the reason.
      message: same(entry.message ?? "", words[0]) ? "" : entry.message ?? "",
      items: failureItems(entry, locale),
    };
  });
  const emptyText = entries.length ? null
    : report.folder_exists === false
      ? t(locale, "No plugin folder in this image; nothing was changed.", "Kein Plugin-Ordner in diesem Image; es wurde nichts geändert.")
      : t(locale, "No plugins found in the folder.", "Keine Plugins im Ordner gefunden.");
  return { folder: report.folder, started: report.started_at ?? null, counts, emptyText, failed };
}
