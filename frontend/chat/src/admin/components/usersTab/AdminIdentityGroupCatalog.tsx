import { text as t, useLocale } from "../../../i18n/index";
import { AdminActionsHeader } from "../AdminActionsHeader";
import { dataAccessAttributesLabel } from "./identityPresentation";
import type { AdminIdentityGroupRow } from "./identityTypes";

import "./identityPages.css";
import { EmptyLine } from "../../../layout/EmptyLine";

function EditIcon() {
  return (
    <svg
      viewBox="0 0 20 20"
      aria-hidden="true"
      width="14"
      height="14"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.7"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d="M4 13.75V16h2.25L14.9 7.35l-2.25-2.25L4 13.75Z" />
    </svg>
  );
}

type AdminIdentityGroupCatalogProps = {
  groups: AdminIdentityGroupRow[];
  onEditGroup: (group: AdminIdentityGroupRow) => void;
  onCreateGroup?: () => void;
};

function GroupRow({ group, onEditGroup }: {
  group: AdminIdentityGroupRow;
  onEditGroup: (group: AdminIdentityGroupRow) => void;
}) {
  const locale = useLocale();
  const editLabel = t(locale, `Edit group ${group.name}`, `Gruppe ${group.name} bearbeiten`);
  return (
    <tr className={group.is_active ? "" : "admin-panel__row--inactive"}>
      <td>
        <strong>{group.name}</strong>
      </td>
      <td className="admin-panel__cell--muted">
        {group.description || t(locale, "No description", "Keine Beschreibung")}
      </td>
      <td className="admin-panel__cell--muted" data-label={t(locale, "Data access attributes", "Datenzugriffsattribute")}>
        {dataAccessAttributesLabel(group.rls_attributes, locale)}
      </td>
      <td className="admin-panel__cell--muted">
        {group.member_count} {t(locale, group.member_count === 1 ? "member" : "members", group.member_count === 1 ? "Mitglied" : "Mitglieder")}
      </td>
      <td>
        <span
          className={`admin-panel__badge ${group.is_active ? "admin-panel__badge--active" : "admin-panel__badge--inactive"}`}
        >
          {group.is_active ? t(locale, "Active", "Aktiv") : t(locale, "Inactive", "Inaktiv")}
        </span>
      </td>
      <td className="admin-users__stack-action">
        <button
          type="button"
          className="admin-users__row-btn"
          title={editLabel}
          aria-label={editLabel}
          onClick={() => onEditGroup(group)}
        >
          <EditIcon />
        </button>
      </td>
    </tr>
  );
}

export function AdminIdentityGroupCatalog({
  groups,
  onEditGroup,
  onCreateGroup,
}: AdminIdentityGroupCatalogProps) {
  const locale = useLocale();
  if (groups.length === 0) {
    return (
      <EmptyLine text={t(locale, "No groups yet.", "Noch keine Gruppen.")}
        action={onCreateGroup ? { label: t(locale, "New group", "Neue Gruppe"), onClick: onCreateGroup } : undefined}
        testId="groups-empty" />
    );
  }
  return (
    <table className="admin-panel__table admin-users__group-table admin-users__stack-table">
      <thead>
        <tr>
          <th>{t(locale, "Group", "Gruppe")}</th>
          <th>{t(locale, "Description", "Beschreibung")}</th>
          <th title={t(locale, "Key = value pairs that database row-level security rules can reference",
            "Schlüssel-Wert-Paare, auf die sich Datenbankregeln zur Zeilensicherheit beziehen können")}>
            {t(locale, "Data access attributes", "Datenzugriffsattribute")}
          </th>
          <th>{t(locale, "Members", "Mitglieder")}</th>
          <th>{t(locale, "Status", "Status")}</th>
          <AdminActionsHeader />
        </tr>
      </thead>
      <tbody>
        {groups.map((group) => <GroupRow key={group.id} group={group} onEditGroup={onEditGroup} />)}
      </tbody>
    </table>
  );
}
