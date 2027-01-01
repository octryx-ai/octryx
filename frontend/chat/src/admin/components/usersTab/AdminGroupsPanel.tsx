import type { FormEvent } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { EmptyLine } from "../../../layout/EmptyLine";
import { AdminGroupEditPanel } from "./AdminGroupEditPanel";
import { AdminIdentityGroupCatalog } from "./AdminIdentityGroupCatalog";
import { IdentityCreatePanel } from "./IdentityCreatePanel";
import type { AdminIdentityGroupRow } from "./identityTypes";

type AdminGroupsPanelProps = {
  groups: AdminIdentityGroupRow[];
  groupName: string;
  groupDescription: string;
  groupError: string | null;
  groupLoading: string | null;
  editingGroup: AdminIdentityGroupRow | null;
  showCreateGroup: boolean;
  setGroupName: (value: string) => void;
  setGroupDescription: (value: string) => void;
  setShowCreateGroup: (value: boolean | ((value: boolean) => boolean)) => void;
  onCreateGroup: (event: FormEvent) => void;
  onRefresh: () => void;
  onEditGroup: (group: AdminIdentityGroupRow) => void;
  onCloseEditPanel: () => void;
  onUpdateGroup: (
    group: AdminIdentityGroupRow,
    payload: {
      description?: string;
      rls_attributes?: Array<{ key: string; value: string }>;
    },
  ) => void;
  onToggleGroup: (group: AdminIdentityGroupRow) => void;
  onDeleteGroup: (group: AdminIdentityGroupRow) => void;
};

export function AdminGroupsPanel({
  groups,
  groupName,
  groupDescription,
  groupError,
  groupLoading,
  editingGroup,
  showCreateGroup,
  setGroupName,
  setGroupDescription,
  setShowCreateGroup,
  onCreateGroup,
  onRefresh,
  onEditGroup,
  onCloseEditPanel,
  onUpdateGroup,
  onToggleGroup,
  onDeleteGroup,
}: AdminGroupsPanelProps) {
  // The open panel follows the saved row, so its status and member count are the stored ones.
  const openGroup = editingGroup ? groups.find((group) => group.id === editingGroup.id) ?? editingGroup : null;
  const unread = Boolean(groupError) && groups.length === 0 && !showCreateGroup;
  const locale = useLocale();
  const title = t(locale, "Groups", "Gruppen");
  // The empty list offers "New group" itself, so the header does not repeat it.
  const offeredBelow = groups.length === 0 && !unread;
  return (
    <div className="admin-users">
      <GroupsHeader title={unread ? title : `${title} (${groups.length})`}
        onNewGroup={offeredBelow ? undefined : () => setShowCreateGroup(true)} />

      {groupError && !unread && !showCreateGroup && !openGroup ? (
        <div className="admin-panel__error" role="alert">{groupError}</div>
      ) : null}

      {showCreateGroup ? (
        <GroupCreatePanel groupName={groupName} groupDescription={groupDescription} groupError={groupError} groupLoading={groupLoading}
          setGroupName={setGroupName} setGroupDescription={setGroupDescription} setShowCreateGroup={setShowCreateGroup}
          onCreateGroup={onCreateGroup} />
      ) : null}

      {unread ? (
        <EmptyLine text={t(locale, `The groups could not be confirmed. ${groupError}`, `Die Gruppen konnten nicht bestätigt werden. ${groupError}`)}
          action={{ label: t(locale, "Try again", "Erneut versuchen"), onClick: onRefresh }}
          testId="groups-unread" />
      ) : (
        <AdminIdentityGroupCatalog
          groups={groups}
          onEditGroup={onEditGroup}
          onCreateGroup={showCreateGroup ? undefined : () => setShowCreateGroup(true)}
        />
      )}

      {openGroup ? (
        <GroupEditPanel key={openGroup.id} editingGroup={openGroup} error={showCreateGroup ? null : groupError} groupLoading={groupLoading} onCloseEditPanel={onCloseEditPanel}
          onUpdateGroup={onUpdateGroup} onToggleGroup={onToggleGroup} onDeleteGroup={onDeleteGroup} />
      ) : null}
    </div>
  );
}

// "New group" in the page header (unless the empty list offers it), and the section title.
function GroupsHeader({ title, onNewGroup }: { title: string; onNewGroup?: () => void }) {
  const locale = useLocale();
  return (
    <>
      {onNewGroup ? <AdminHeaderActions>
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={onNewGroup}
          data-testid="group-create-open"
        >
          {t(locale, "+ New group", "+ Neue Gruppe")}
        </button>
      </AdminHeaderActions> : null}
      <div className="admin-panel__section-header">
        <span>{title}</span>
      </div>
    </>
  );
}

// The "New group" side panel: name and description.
function GroupCreatePanel({ groupName, groupDescription, groupError, groupLoading, setGroupName, setGroupDescription,
  setShowCreateGroup, onCreateGroup }: Pick<AdminGroupsPanelProps, "groupName" | "groupDescription" | "groupError" | "groupLoading"
  | "setGroupName" | "setGroupDescription" | "setShowCreateGroup" | "onCreateGroup">) {
  const locale = useLocale();
  return (
    <IdentityCreatePanel title={t(locale, "New group", "Neue Gruppe")} section={t(locale, "Group", "Gruppe")} formId="admin-group-create-form"
      submitLabel={t(locale, "Create group", "Gruppe erstellen")} busyLabel={t(locale, "Creating…", "Wird erstellt…")} busy={groupLoading === "create"} error={groupError} onSubmit={onCreateGroup}
      onClose={() => setShowCreateGroup(false)} testId="group-create-panel">
      <label className="admin-panel__field">
        <span>
          {t(locale, "Group name", "Gruppenname")} <span className="admin-users__form-required" aria-hidden="true">*</span>
        </span>
        <input
          value={groupName}
          onChange={(e) => setGroupName(e.target.value)}
          required
        />
      </label>
      <label className="admin-panel__field">
        <span>{t(locale, "Description", "Beschreibung")}</span>
        <input
          value={groupDescription}
          onChange={(e) => setGroupDescription(e.target.value)}
        />
      </label>
    </IdentityCreatePanel>
  );
}

// The edit panel of one group; deleting the group also closes it.
function GroupEditPanel({ editingGroup, error, groupLoading, onCloseEditPanel, onUpdateGroup, onToggleGroup, onDeleteGroup }: {
  editingGroup: AdminIdentityGroupRow;
  error: string | null;
} & Pick<AdminGroupsPanelProps, "groupLoading" | "onCloseEditPanel" | "onUpdateGroup" | "onToggleGroup" | "onDeleteGroup">) {
  return (
    <AdminGroupEditPanel
      group={editingGroup}
      error={error}
      groupLoading={groupLoading}
      onClose={onCloseEditPanel}
      onUpdateGroup={(group, payload) => onUpdateGroup(group, payload)}
      onToggleGroup={onToggleGroup}
      onDeleteGroup={(group) => {
        onDeleteGroup(group);
        onCloseEditPanel();
      }}
    />
  );
}
