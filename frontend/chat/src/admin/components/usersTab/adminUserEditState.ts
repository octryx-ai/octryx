// Form state and save handlers of the admin user edit panel: each section saves on its own and shows its own outcome.
import { type FormEvent, useState } from "react";

import type { AdminUserEditPanelProps } from "./adminUserEditTypes";
import type { AdminUserRow } from "./identityTypes";
import type { SectionNoteValue } from "./userEditPanelParts";

type SectionKey = "profile" | "roles" | "groups" | "password";

export function useAdminUserEditState(user: AdminUserRow | null) {
  const [username, setUsername] = useState(user?.username ?? "");
  const [email, setEmail] = useState(user?.email ?? "");
  const [displayName, setDisplayName] = useState(user?.display_name ?? "");
  const [accountType, setAccountType] = useState(user?.account_type ?? "human");
  // All assigned roles are kept, including ones mapped from SSO; saving sends the full list.
  const [selectedRoles, setSelectedRoles] = useState<string[]>(
    user?.roles ?? [],
  );
  const [selectedGroupIds, setSelectedGroupIds] = useState(
    user?.groups.map((g) => g.id) ?? [],
  );
  const [newPassword, setNewPassword] = useState("");
  const [saving, setSaving] = useState<Partial<Record<SectionKey, boolean>>>({});
  const [notes, setNotes] = useState<Partial<Record<SectionKey, SectionNoteValue>>>({});
  return {
    username, setUsername, email, setEmail, displayName, setDisplayName, accountType, setAccountType,
    selectedRoles, setSelectedRoles, selectedGroupIds, setSelectedGroupIds, newPassword, setNewPassword,
    saving, setSaving, notes, setNotes,
  };
}

export type AdminUserEditState = ReturnType<typeof useAdminUserEditState>;
type SaveCallbacks = Pick<AdminUserEditPanelProps, "onSaveProfile" | "onSaveRole" | "onSaveGroups" | "onResetPassword">;

const OK_NOTE_MS = 2500;

/** Runs one section's request; a rejection, or an answer of `false`, stays in the section as its error. */
async function runSection(s: AdminUserEditState, key: SectionKey, request: () => unknown, done: string, refused: string) {
  const note = (value: SectionNoteValue) => s.setNotes((current) => ({ ...current, [key]: value }));
  s.setSaving((current) => ({ ...current, [key]: true }));
  note(null);
  try {
    if (await request() === false) {
      note({ tone: "error", text: refused });
      return false;
    }
    note({ tone: "ok", text: done });
    setTimeout(() => s.setNotes((current) => (current[key]?.tone === "ok" ? { ...current, [key]: null } : current)), OK_NOTE_MS);
    return true;
  } catch (error) {
    note({ tone: "error", text: error instanceof Error && error.message ? error.message : refused });
    return false;
  } finally {
    s.setSaving((current) => ({ ...current, [key]: false }));
  }
}

export function createAdminUserEditHandlers(user: AdminUserRow, s: AdminUserEditState, props: SaveCallbacks) {
  const handleSaveProfile = async (e: FormEvent) => {
    e.preventDefault();
    await runSection(s, "profile", () => props.onSaveProfile(user.id, {
      username: s.username,
      email: s.email,
      display_name: s.displayName,
      account_type: s.accountType,
    }), "Saved", "The profile was not saved.");
  };

  const handleResetPassword = async (e: FormEvent) => {
    e.preventDefault();
    if (!s.newPassword) return;
    const reset = await runSection(s, "password", () => props.onResetPassword(user.id, s.newPassword), "Password reset", "The password was not reset.");
    if (reset) s.setNewPassword("");
  };

  const handleSaveRole = () =>
    runSection(s, "roles", () => props.onSaveRole(user.id, s.selectedRoles), "Saved", "The roles were not saved.");

  const handleSaveGroups = () =>
    runSection(s, "groups", () => props.onSaveGroups(user, s.selectedGroupIds), "Saved", "The groups were not saved.");

  return { handleSaveProfile, handleResetPassword, handleSaveRole, handleSaveGroups };
}
