import { useState, type FormEvent } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { formatDate } from "../../../features/format/dateTime";
import { SidePanel } from "../../../layout/SidePanel";
import { AdminIdentityGroupRlsEditor } from "./AdminIdentityGroupRlsEditor";
import type { AdminIdentityGroupRow } from "./identityTypes";
import { SectionNote } from "./userEditPanelParts";

type AdminGroupEditPanelProps = {
  group: AdminIdentityGroupRow;
  groupLoading: string | null;
  onClose: () => void;
  onUpdateGroup: (
    group: AdminIdentityGroupRow,
    payload: {
      description?: string;
      rls_attributes?: Array<{ key: string; value: string }>;
    },
  ) => void;
  onToggleGroup: (group: AdminIdentityGroupRow) => void;
  onDeleteGroup: (group: AdminIdentityGroupRow) => void;
  // The last refused change; the panel shows it, not the page behind.
  error?: string | null;
};

// The group's facts: members, status, data access attributes and creation date.
function GroupInfoSection({ group }: { group: AdminIdentityGroupRow }) {
  const locale = useLocale();
  return (
    <section className="user-edit-panel__section">
      <p className="user-edit-panel__section-label">Info</p>
      <div className="role-edit-panel__info-grid">
        <div className="role-edit-panel__info-item">
          <span className="role-edit-panel__info-key">{t(locale, "Members", "Mitglieder")}</span>
          <span className="role-edit-panel__info-val">
            {group.member_count}
          </span>
        </div>
        <div className="role-edit-panel__info-item">
          <span className="role-edit-panel__info-key">Status</span>
          <span
            className={`admin-panel__badge ${group.is_active ? "admin-panel__badge--active" : "admin-panel__badge--inactive"}`}
          >
            {group.is_active ? t(locale, "Active", "Aktiv") : t(locale, "Inactive", "Inaktiv")}
          </span>
        </div>
        <div className="role-edit-panel__info-item">
          <span className="role-edit-panel__info-key">
            {t(locale, "Data access attributes", "Datenzugriffsattribute")}
          </span>
          <span className="role-edit-panel__info-val">
            {group.rls_attributes.length}
          </span>
        </div>
        <div className="role-edit-panel__info-item">
          <span className="role-edit-panel__info-key">{t(locale, "Created", "Erstellt")}</span>
          <span className="role-edit-panel__info-val">
            {group.created_at
              ? formatDate(group.created_at)
              : "—"}
          </span>
        </div>
      </div>
    </section>
  );
}

// Deactivate (after naming the members it reaches) / reactivate, and delete (only a group without members).
function GroupStatusActions({ group, groupLoading, onToggleGroup, onDeleteGroup }: Pick<AdminGroupEditPanelProps, "group" | "groupLoading" | "onToggleGroup" | "onDeleteGroup">) {
  const locale = useLocale();
  const members = group.member_count;
  const [confirming, setConfirming] = useState(false);
  return (
    <>
      {confirming ? (
        <ConfirmDialog title={t(locale, `Deactivate group ${group.name}?`, `Gruppe ${group.name} deaktivieren?`)}
          confirmLabel={t(locale, `Deactivate ${group.name}`, `${group.name} deaktivieren`)} onCancel={() => setConfirming(false)}
          onConfirm={() => { setConfirming(false); onToggleGroup(group); }}>
          <p>
            {t(locale,
              `The group becomes inactive for its ${members} member${members === 1 ? "" : "s"} across the platform. Memberships and data access attributes stay, and you can reactivate it later.`,
              `Die Gruppe wird plattformweit für ${members} ${members === 1 ? "Mitglied" : "Mitglieder"} inaktiv. Mitgliedschaften und Datenzugriffsattribute bleiben erhalten, und Sie können die Gruppe später wieder aktivieren.`)}
          </p>
        </ConfirmDialog>
      ) : null}
      <section className="user-edit-panel__section">
        <div className="user-edit-panel__row">
          <button
            type="button"
            className="admin-panel__action-btn"
            onClick={() => (group.is_active ? setConfirming(true) : onToggleGroup(group))}
            disabled={groupLoading === `toggle:${group.id}`}
          >
            {groupLoading === `toggle:${group.id}`
              ? t(locale, "Saving…", "Wird gespeichert…")
              : group.is_active
                ? t(locale, "Deactivate", "Deaktivieren")
                : t(locale, "Reactivate", "Wieder aktivieren")}
          </button>
        </div>
      </section>

      <section className="user-edit-panel__section">
        <p className="user-edit-panel__section-label">{t(locale, "Danger zone", "Gefahrenbereich")}</p>
        {members > 0 ? (
          <p className="admin-panel__hint">
            {t(locale,
              `This group has ${members} member${members === 1 ? "" : "s"} and cannot be deleted. Remove all members first.`,
              `Diese Gruppe hat ${members} ${members === 1 ? "Mitglied" : "Mitglieder"} und kann nicht gelöscht werden. Entfernen Sie zuerst alle Mitglieder.`)}
          </p>
        ) : (
          <button
            type="button"
            className="admin-panel__danger-btn"
            onClick={() => onDeleteGroup(group)}
            disabled={groupLoading === `delete:${group.id}`}
          >
            {groupLoading === `delete:${group.id}`
              ? t(locale, "Deleting…", "Wird gelöscht…")
              : t(locale, "Delete group", "Gruppe löschen")}
          </button>
        )}
      </section>
    </>
  );
}

// The description with its own Save; the typed text lives in the panel.
function GroupDescriptionSection({ group, groupLoading, description, setDescription, onUpdateGroup }: Pick<AdminGroupEditPanelProps, "group" | "groupLoading" | "onUpdateGroup"> & {
  description: string;
  setDescription: (value: string) => void;
}) {
  const locale = useLocale();
  return (
    <section className="user-edit-panel__section">
      <p className="user-edit-panel__section-label">{t(locale, "Description", "Beschreibung")}</p>
      <div className="user-edit-panel__row">
        <input
          className="user-edit-panel__select"
          value={description}
          onChange={(e) => setDescription(e.target.value)}
          aria-label={t(locale, "Group description", "Beschreibung der Gruppe")}
          placeholder={t(locale, "What is this group for?", "Wofür ist diese Gruppe da?")}
        />
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => onUpdateGroup(group, { description })}
          disabled={groupLoading === `update:${group.id}`}
        >
          {groupLoading === `update:${group.id}` ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save", "Speichern")}
        </button>
      </div>
    </section>
  );
}

export function AdminGroupEditPanel({
  group,
  groupLoading,
  onClose,
  onUpdateGroup,
  onToggleGroup,
  onDeleteGroup,
  error = null,
}: AdminGroupEditPanelProps) {
  const locale = useLocale();
  const [description, setDescription] = useState(group.description ?? "");

  return (
    <SidePanel title={group.name} subtitle={t(locale, "Edit group", "Gruppe bearbeiten")} onClose={onClose} testId="group-edit-panel">
      <SectionNote note={error ? { tone: "error", text: error } : null} />
      <GroupInfoSection group={group} />

      <GroupDescriptionSection group={group} groupLoading={groupLoading} description={description} setDescription={setDescription}
        onUpdateGroup={onUpdateGroup} />

      <section className="user-edit-panel__section">
        <p className="user-edit-panel__section-label">{t(locale, "Data access attributes", "Datenzugriffsattribute")}</p>
        <AdminIdentityGroupRlsEditor
          group={group}
          loading={groupLoading === `rls:${group.id}`}
          onSave={(attributes) =>
            onUpdateGroup(group, { rls_attributes: attributes })
          }
        />
      </section>

      <GroupStatusActions group={group} groupLoading={groupLoading} onToggleGroup={onToggleGroup} onDeleteGroup={onDeleteGroup} />
    </SidePanel>
  );
}
