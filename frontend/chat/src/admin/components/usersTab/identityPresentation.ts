import type { Locale } from "../../../i18n/index";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";

// Plain-language copy for the identity pages. Role semantics are unchanged:
// the backend treats the role named "admin" as full access by name
// (admin_access_service.is_global_admin); the other core roles only carry the
// permissions seeded in bootstrap.py.
const CORE_ROLE_SUMMARIES: Record<string, Record<Locale, string>> = {
  admin: {
    en: "Full platform access (built-in). Permissions below are not needed.",
    de: "Voller Plattformzugriff (integriert). Einzelne Berechtigungen sind nicht nötig.",
  },
  operator: {
    en: "Signs in, manages own API keys and may use operator tools in chat.",
    de: "Meldet sich an, verwaltet eigene API-Schlüssel und darf Operator-Werkzeuge im Chat verwenden.",
  },
  viewer: {
    en: "Signs in and manages own API keys; workspace access comes from workspace roles.",
    de: "Meldet sich an und verwaltet eigene API-Schlüssel; der Workspace-Zugriff ergibt sich aus Workspace-Rollen.",
  },
  technical: {
    en: "Bot or integration account: reads own API keys, no interactive sign-in permission.",
    de: "Bot- oder Integrationskonto: liest eigene API-Schlüssel, keine Berechtigung zur interaktiven Anmeldung.",
  },
};

export const BUILT_IN_ADMIN_PERMISSIONS_LABEL = "Full platform access (built-in)";

function isSeededDefaultDescription(roleName: string, description: string): boolean {
  const value = description.trim().toLowerCase();
  return !value || value === `default ${roleName.toLowerCase()} role`;
}

export function roleDescription(role: { name: string; description?: string | null; is_core?: boolean }, locale: Locale = "en"): string {
  const description = String(role.description || "");
  const summary = CORE_ROLE_SUMMARIES[role.name]?.[locale];
  if (role.is_core && summary && isSeededDefaultDescription(role.name, description)) {
    return summary;
  }
  return description.trim();
}

export function rolePermissionsLabel(role: { name: string; permissions?: unknown[] | null }, locale: Locale = "en"): string {
  if (role.name === "admin") {
    return locale === "de" ? "Voller Plattformzugriff (integriert)" : BUILT_IN_ADMIN_PERMISSIONS_LABEL;
  }
  const count = Array.isArray(role.permissions) ? role.permissions.length : 0;
  if (locale === "de") return `${count} ${count === 1 ? "Berechtigung" : "Berechtigungen"}`;
  return `${count} permission${count === 1 ? "" : "s"}`;
}

// Group "RLS attributes" are key/value pairs that the database tool exposes
// as group.rls.<key> filter tokens for members of the group.
export function dataAccessAttributesLabel(attributes: ReadonlyArray<{ key: string; value: string }>, locale: Locale = "en"): string {
  if (!attributes.length) return locale === "de" ? "Keine" : "None";
  return attributes.map((attribute) => `${attribute.key} = ${attribute.value}`).join(", ");
}

/** Why a person cannot work, the account status first because it overrides every role; null when nothing blocks them. */
export function accessCause(row: {
  user: { is_active: boolean };
  roles: string[];
  effective: { can_use_chat: boolean; visible_project_count: number };
}, locale: Locale = "en"): string | null {
  const de = locale === "de";
  if (!row.user.is_active) return de ? "Das Konto ist inaktiv." : "The account is inactive.";
  if (!row.effective.can_use_chat) {
    if (row.roles.length) return de ? "Keine zugewiesene Rolle erlaubt den Chat." : "No assigned role allows chat.";
    return de ? "Es ist keine Rolle zugewiesen." : "No role is assigned.";
  }
  if (row.effective.visible_project_count === 0) {
    return de ? "Für diese Person ist kein Workspace sichtbar." : "No Workspace is visible to this person.";
  }
  return null;
}

export type AccessFix = { label: string; tab: AdminTab };

// Access check: link a blocked row to the page that can fix it.
export function accessFixForRow(row: {
  user: { is_active: boolean };
  effective: { can_use_chat: boolean; assigned_project_count: number };
}, locale: Locale = "en"): AccessFix | null {
  if (!row.user.is_active || !row.effective.can_use_chat) {
    return { label: locale === "de" ? "Benutzerkonten öffnen" : "Open user accounts", tab: "users" };
  }
  if (row.effective.assigned_project_count === 0) {
    return { label: locale === "de" ? "Workspaces öffnen" : "Open workspaces", tab: "projects" };
  }
  return null;
}
