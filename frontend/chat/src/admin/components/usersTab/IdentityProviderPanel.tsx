// Settings side panel of one identity provider: provider fields, claim mappings, provisioning and group mappings.
import { text as t, useLocale } from "../../../i18n/index";
import { FormSection } from "../../../layout/FormSection";
import { SidePanel } from "../../../layout/SidePanel";
import { GroupMappingEditor } from "./GroupMappingEditor";
import type {
  AdminIdentityGroupRow,
  AdminIdentityProviderRow,
  AdminRoleRow,
} from "./identityTypes";
import type { IdentityProviderMappingDraft } from "./useAdminIdentityProviders";
import { SectionNote, type SectionNoteValue } from "./userEditPanelParts";

const CLAIM_FIELDS = [
  ["subject", "Subject claim", "Claim für die Benutzerkennung (subject)"],
  ["email", "Email claim", "Claim für die E-Mail-Adresse"],
  ["username", "Username claim", "Claim für den Benutzernamen"],
  ["display_name", "Display-name claim", "Claim für den Anzeigenamen"],
  ["groups", "Groups claim", "Claim für die Gruppen"],
] as const;

function toggleSetValue(
  current: Set<string>,
  value: string,
  checked: boolean,
): Set<string> {
  const next = new Set(current);
  if (checked) {
    next.add(value);
  } else {
    next.delete(value);
  }
  return next;
}

type Update = (patch: Partial<IdentityProviderMappingDraft>) => void;

/** One identity provider's settings; the outcome of the last save stands beside Save changes, so it is never off screen. */
export function IdentityProviderPanel({ provider, draft, roles, groups, saving, note, onUpdateDraft, onSave, onClose }: {
  provider: AdminIdentityProviderRow;
  draft: IdentityProviderMappingDraft;
  roles: AdminRoleRow[];
  groups: AdminIdentityGroupRow[];
  saving: boolean;
  note?: SectionNoteValue;
  onUpdateDraft: (
    providerId: string,
    updater: (
      draft: IdentityProviderMappingDraft,
    ) => IdentityProviderMappingDraft,
  ) => void;
  onSave: (provider: AdminIdentityProviderRow) => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const update = (patch: Partial<IdentityProviderMappingDraft>) => onUpdateDraft(provider.id, (current) => ({ ...current, ...patch }));
  return (
    <SidePanel
      title={provider.name}
      subtitle={`${(provider.providerType || "").toUpperCase()} · ${provider.issuerUrl || t(locale, "issuer not set", "Aussteller nicht festgelegt")}`}
      onClose={onClose}
      testId="oidc-provider-panel"
      footer={(
        <>
          <SectionNote note={note} />
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={saving}
            onClick={() => onSave(provider)} data-testid="oidc-provider-save">
            {saving ? t(locale, "Saving...", "Wird gespeichert…") : t(locale, "Save changes", "Änderungen speichern")}
          </button>
        </>
      )}
    >
      <div className="admin-users__provider-form">
      {provider.isActive && !draft.isActive ? (
        <p className="user-edit-panel__note user-edit-panel__note--warn" role="status">
          {t(locale, "Saving turns this sign-in off for everyone on the platform who uses it.",
            "Beim Speichern wird diese Anmeldung für alle abgeschaltet, die sie auf der Plattform verwenden.")}
        </p>
      ) : null}
      <ProviderSection draft={draft} update={update} />
      <ClaimMappingsSection draft={draft} update={update} />
      <NewUsersSection draft={draft} roles={roles} groups={groups} update={update} />
      <FormSection title={t(locale, "Group mappings", "Gruppenzuordnungen")}>
        <GroupMappingEditor title={t(locale, "External group to local roles", "Externe Gruppe zu lokalen Rollen")} testId={`provider-role-mappings-${provider.id}`}
          rows={draft.groupRoleMappings}
          options={roles.map((role) => ({ value: role.name, label: role.name }))}
          onChange={(rows) => update({ groupRoleMappings: rows })} />
        <GroupMappingEditor title={t(locale, "External group to local groups", "Externe Gruppe zu lokalen Gruppen")} testId={`provider-group-mappings-${provider.id}`}
          rows={draft.groupGroupMappings}
          options={groups.map((group) => ({ value: group.id, label: group.name }))}
          onChange={(rows) => update({ groupGroupMappings: rows })} />
      </FormSection>
      </div>
    </SidePanel>
  );
}

function ProviderSection({ draft, update }: { draft: IdentityProviderMappingDraft; update: Update }) {
  const locale = useLocale();
  const field = (label: string, key: "name" | "issuerUrl" | "discoveryUrl" | "clientId" | "scopes") => (
    <label className="admin-panel__field">
      <span>{label}</span>
      <input className="admin-panel__input" value={draft[key]} onChange={(event) => update({ [key]: event.target.value })} />
    </label>
  );
  return (
    <FormSection title={t(locale, "Provider", "Anbieter")}>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={draft.isActive} onChange={(event) => update({ isActive: event.target.checked })} />
        <span>{t(locale, "Active", "Aktiv")}</span>
      </label>
      {field(t(locale, "Provider name", "Name des Anbieters"), "name")}
      {field(t(locale, "Issuer URL", "Aussteller-URL"), "issuerUrl")}
      {field("Discovery URL", "discoveryUrl")}
      {field(t(locale, "Client ID", "Client-ID"), "clientId")}
      {field("Scopes", "scopes")}
    </FormSection>
  );
}

function ClaimMappingsSection({ draft, update }: { draft: IdentityProviderMappingDraft; update: Update }) {
  const locale = useLocale();
  return (
    <FormSection title={t(locale, "Claim mappings", "Claim-Zuordnungen")}>
      {CLAIM_FIELDS.map(([key, english, german]) => (
        <label key={key} className="admin-panel__field">
          <span>{t(locale, english, german)}</span>
          <input
            className="admin-panel__input"
            value={draft.claimMappings[key] || ""}
            onChange={(event) => update({ claimMappings: { ...draft.claimMappings, [key]: event.target.value } })}
          />
        </label>
      ))}
    </FormSection>
  );
}

function NewUsersSection({ draft, roles, groups, update }: {
  draft: IdentityProviderMappingDraft;
  roles: AdminRoleRow[];
  groups: AdminIdentityGroupRow[];
  update: Update;
}) {
  const locale = useLocale();
  return (
    <FormSection title={t(locale, "New users", "Neue Benutzer")}>
      <label className="admin-panel__checkbox">
        <input type="checkbox" checked={draft.autoProvisionUsers} onChange={(event) => update({ autoProvisionUsers: event.target.checked })} />
        <span>{t(locale, "Create users at their first sign-in", "Benutzer bei der ersten Anmeldung anlegen")}</span>
      </label>
      <div className="admin-users__mapping-columns">
        <div>
          <strong>{t(locale, "Default roles", "Standardrollen")}</strong>
          <div className="admin-users__provider-checks">
            {roles.map((role) => (
              <label key={role.id} className="admin-users__role-chip admin-panel__checkbox">
                <input
                  type="checkbox"
                  checked={draft.defaultRoles.has(role.name)}
                  onChange={(event) => update({ defaultRoles: toggleSetValue(draft.defaultRoles, role.name, event.target.checked) })}
                />
                <span>{role.name}</span>
              </label>
            ))}
          </div>
        </div>
        <div>
          <strong>{t(locale, "Default groups", "Standardgruppen")}</strong>
          <div className="admin-users__provider-checks">
            {groups.map((group) => (
              <label key={group.id} className="admin-users__role-chip admin-panel__checkbox">
                <input
                  type="checkbox"
                  checked={draft.defaultGroupIds.has(group.id)}
                  onChange={(event) => update({ defaultGroupIds: toggleSetValue(draft.defaultGroupIds, group.id, event.target.checked) })}
                />
                <span>{group.name}</span>
              </label>
            ))}
          </div>
        </div>
      </div>
    </FormSection>
  );
}
