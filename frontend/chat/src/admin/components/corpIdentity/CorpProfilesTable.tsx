// Table of corporate identity profiles with per-type template counts and row actions.
import { text, useLocale } from "../../../i18n/index";
import type { useAdminCorpIdentity } from "../../hooks/useAdminCorpIdentity";
import type { AdminCorpIdentityProfile, OfficeTemplateEntry, OfficeTemplateType } from "../../types/adminPanelTypes.runtimeCorp";
import { DocTypeIcon, EditIcon } from "./corpIdentityIcons";

type CorpIdentityState = ReturnType<typeof useAdminCorpIdentity>;

const DOC_TYPES: OfficeTemplateType[] = ["pptx", "docx", "xlsx"];

function templatesByType(profile: AdminCorpIdentityProfile) {
  return (profile.templates || {}) as Record<string, OfficeTemplateEntry[]>;
}

function totalTemplates(profile: AdminCorpIdentityProfile) {
  const t = templatesByType(profile);
  return (t.pptx?.length || 0) + (t.docx?.length || 0) + (t.xlsx?.length || 0);
}

export function CorpProfilesTable({ state }: { state: CorpIdentityState }) {
  const locale = useLocale();
  return (
    <table className="admin-panel__table">
      <thead>
        <tr>
          <th>{text(locale, "Profile", "Profil")}</th>
          <th>{text(locale, "Theme", "Design")}</th>
          <th>{text(locale, "Font", "Schrift")}</th>
          <th>{text(locale, "Templates", "Vorlagen")}</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        {state.corpIdentityProfiles.map((profile) => (
          <CorpProfileRow key={profile.id} profile={profile} state={state} />
        ))}
      </tbody>
    </table>
  );
}

function CorpProfileRow({ profile, state }: { profile: AdminCorpIdentityProfile; state: CorpIdentityState }) {
  const locale = useLocale();
  const summary = profile.summary || {};
  return (
    <tr>
      <td>
        <strong>{profile.name}</strong>
        {profile.is_default ? (
          <span className="admin-panel__badge admin-panel__badge--active corp-default-badge">
            {text(locale, "Default", "Standard")}
          </span>
        ) : null}
      </td>
      <td className="admin-panel__cell--muted">
        {summary.theme_name || "—"}
      </td>
      <td className="admin-panel__cell--muted">
        {summary.font_family || "—"}
      </td>
      <td className="admin-panel__cell--muted">
        <TemplateTypeCounts profile={profile} />
      </td>
      <td>
        <CorpProfileActions profile={profile} state={state} />
      </td>
    </tr>
  );
}

function TemplateTypeCounts({ profile }: { profile: AdminCorpIdentityProfile }) {
  const locale = useLocale();
  const t = templatesByType(profile);
  return (
    <div className="corp-type-counts">
      {DOC_TYPES.map((dt) => {
        const items = t[dt] || [];
        return items.length > 0 ? (
          <span
            key={dt}
            className="corp-chip corp-type-counts__chip"
            title={items
              .map((i) => i.display_name || i.source_file_name)
              .join(", ")}
          >
            <DocTypeIcon type={dt} />
            {items.length}
          </span>
        ) : null;
      })}
      {totalTemplates(profile) === 0 && <span className="corp-type-counts__none">{text(locale, "none", "keine")}</span>}
    </div>
  );
}

function CorpProfileActions({ profile, state }: { profile: AdminCorpIdentityProfile; state: CorpIdentityState }) {
  const locale = useLocale();
  return (
    <div className="admin-users__row-actions">
      <button
        type="button"
        className="admin-users__row-btn"
        title={text(locale, "Manage templates", "Vorlagen verwalten")}
        onClick={() => void state.loadCorpIdentityDetail(profile.id)}
      >
        <EditIcon />
      </button>
      {!profile.is_default ? (
        <button
          type="button"
          className="admin-users__row-btn admin-users__row-btn--danger"
          title={text(locale, "Delete profile", "Profil löschen")}
          onClick={() =>
            void state.handleDeleteCorpIdentity(profile.id, profile.name)
          }
        >
          ×
        </button>
      ) : null}
    </div>
  );
}
