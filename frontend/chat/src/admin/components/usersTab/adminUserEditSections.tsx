// Roles and password sections of the admin user edit panel.
import type { FormEvent } from "react";

import { MultiSelect } from "./UserEditMultiSelect";
import { SectionLabel, SectionNote, type SectionNoteValue } from "./userEditPanelParts";

export function AdminUserRolesSection({ roleOptions, selectedRoles, setSelectedRoles, note, roleSaving, onSave }: {
  roleOptions: { id: string; name: string }[];
  selectedRoles: string[];
  setSelectedRoles: (roles: string[]) => void;
  note?: SectionNoteValue;
  roleSaving: boolean;
  onSave: () => void;
}) {
  return (
    <section className="user-edit-panel__section">
      <SectionLabel>Roles</SectionLabel>
      <div className="user-edit-panel__row">
        <MultiSelect
          options={roleOptions}
          selectedIds={selectedRoles}
          onChange={setSelectedRoles}
          noun={{ one: "role", many: "roles" }}
        />
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={onSave}
          disabled={roleSaving}
        >
          {roleSaving ? "Saving…" : "Save"}
        </button>
      </div>
      <SectionNote note={note} />
    </section>
  );
}

export function AdminUserPasswordSection({ newPassword, setNewPassword, note, pwSaving, onSubmit }: {
  newPassword: string;
  setNewPassword: (password: string) => void;
  note?: SectionNoteValue;
  pwSaving: boolean;
  onSubmit: (event: FormEvent) => void;
}) {
  return (
    <section className="user-edit-panel__section">
      <SectionLabel>Reset password</SectionLabel>
      <form className="user-edit-panel__row" onSubmit={onSubmit}>
        <input
          type="password"
          className="user-edit-panel__pw-input"
          value={newPassword}
          onChange={(e) => setNewPassword(e.target.value)}
          minLength={8}
          required
          autoComplete="new-password"
          aria-label="New password"
          placeholder="New password (min 8 chars)"
        />
        <button
          type="submit"
          className="admin-panel__action-btn"
          disabled={pwSaving}
        >
          {pwSaving ? "Resetting…" : "Reset"}
        </button>
      </form>
      <SectionNote note={note} />
    </section>
  );
}
