// The change log of work roles in words: the audit sentence and before → after per changed field. Pure.
import { text as t, type Locale } from "../../../i18n/index";
import type { AuditEvent, WorkFunction } from "./workRolesTypes";

type FunctionName = Pick<WorkFunction, "key" | "name">;

const onOff = (value: unknown, locale: Locale) => (value ? t(locale, "on", "ein") : t(locale, "off", "aus"));

/** The action in words ("turned Trusted on for Product owner"). */
export function auditSentence(event: Pick<AuditEvent, "action" | "target_label" | "after">, locale: Locale = "en"): string {
  const target = event.target_label || t(locale, "an item", "ein Eintrag");
  const after = event.after ?? {};
  switch (event.action) {
    case "function.created": return t(locale, `created the function ${target}`, `Funktion angelegt: ${target}`);
    case "function.updated": return t(locale, `changed the function ${target}`, `Funktion geändert: ${target}`);
    case "function.tools_changed": return t(locale, `changed the tools of ${target}`, `Werkzeuge geändert: ${target}`);
    case "function.deleted": return t(locale, `deleted the function ${target}`, `Funktion gelöscht: ${target}`);
    case "role.created": return t(locale, `created the role ${target}`, `Rolle angelegt: ${target}`);
    case "role.updated":
      if ("is_active" in after && Object.keys(after).length === 1) {
        return after.is_active
          ? t(locale, `activated the role ${target}`, `Rolle aktiviert: ${target}`)
          : t(locale, `deactivated the role ${target}`, `Rolle deaktiviert: ${target}`);
      }
      return t(locale, `changed the role ${target}`, `Rolle geändert: ${target}`);
    case "role.trusted_changed":
      return t(locale, `turned Trusted ${onOff(after.trusted, "en")} for ${target}`, `„Vertrauenswürdig“ ${onOff(after.trusted, "de")}geschaltet: ${target}`);
    case "role.deleted": return t(locale, `deleted the role ${target}`, `Rolle gelöscht: ${target}`);
    case "assignment.created": return t(locale, `assigned ${target}`, `Zugewiesen: ${target}`);
    case "assignment.activated": return t(locale, `activated the assignment ${target}`, `Zuweisung aktiviert: ${target}`);
    case "assignment.revoked": return t(locale, `revoked ${target}`, `Entzogen: ${target}`);
    case "settings.role_based_tools_changed":
      return t(locale, `turned Role-based tools ${onOff(after.role_based_tools, "en")} in ${target}`,
        `Rollenbasierte Werkzeuge ${onOff(after.role_based_tools, "de")}geschaltet: ${target}`);
    case "sso_mapping.changed": return t(locale, `changed the SSO mapping of ${target}`, `SSO-Zuordnung geändert: ${target}`);
    default: return t(locale, `changed ${target}`, `Geändert: ${target}`);
  }
}

const FIELD_LABEL: Record<string, [english: string, german: string]> = {
  name: ["Name", "Name"], description: ["Description", "Beschreibung"], trusted: ["Trusted", "Vertrauenswürdig"],
  is_active: ["Active", "Aktiv"], function_keys: ["Functions", "Funktionen"],
  delivery_connections: ["Write connections", "Schreibverbindungen"], connection_ids: ["Connections", "Verbindungen"],
  command_policy: ["Command rules", "Befehlsregeln"], role_based_tools: ["Role-based tools", "Rollenbasierte Werkzeuge"],
  groups_claim: ["Groups claim", "Gruppen-Claim"], roles_claim: ["Roles claim", "Rollen-Claim"], tools: ["Tools", "Werkzeuge"],
};

function valueText(key: string, value: unknown, functions: FunctionName[], locale: Locale): string {
  const none = t(locale, "none", "keine");
  if (value === null || value === undefined || value === "") return none;
  if (typeof value === "boolean") return onOff(value, locale);
  if (key === "function_keys" && Array.isArray(value)) {
    return value.map((item) => functions.find((fn) => fn.key === String(item))?.name || String(item)).join(", ") || none;
  }
  if (key === "delivery_connections") {
    return value === "all" ? t(locale, "all connections", "alle Verbindungen") : t(locale, "selected connections", "ausgewählte Verbindungen");
  }
  if (Array.isArray(value)) return value.length ? value.map(String).join(", ") : none;
  if (typeof value === "object") {
    const policy = value as { allow?: unknown[]; deny?: unknown[] };
    if (Array.isArray(policy.allow) || Array.isArray(policy.deny)) {
      const allow = policy.allow?.length ?? 0;
      const deny = policy.deny?.length ?? 0;
      return t(locale, `allow ${allow}, deny ${deny}`, `${allow} erlaubt, ${deny} verboten`);
    }
    return t(locale, "changed", "geändert");
  }
  return String(value);
}

/** Before → after per changed field, in words. */
export function auditChanges(event: Pick<AuditEvent, "before" | "after">, functions: FunctionName[] = [], locale: Locale = "en"): string[] {
  const before = event.before ?? {};
  const after = event.after ?? {};
  const keys = Array.from(new Set([...Object.keys(before), ...Object.keys(after)]));
  return keys
    .filter((key) => JSON.stringify(before[key]) !== JSON.stringify(after[key]))
    .map((key) => {
      const known = FIELD_LABEL[key];
      const label = known ? t(locale, known[0], known[1]) : key.replace(/_/g, " ");
      if (!(key in before)) return `${label}: ${valueText(key, after[key], functions, locale)}`;
      return `${label}: ${valueText(key, before[key], functions, locale)} → ${valueText(key, after[key], functions, locale)}`;
    });
}
