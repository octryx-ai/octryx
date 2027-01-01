import { useEffect, useRef, useState } from "react";
import type { AdminUserRow } from "./identityTypes";

type CreateFormState = { showCreateUser: boolean; formLoading: boolean; totalUsers: number; newUsername: string };

/** True for the row of the user created last; the server may change the case of a username. */
export function isCreatedUser(user: AdminUserRow, created: string | null): boolean {
  return created !== null && user.username.toLowerCase() === created.toLowerCase();
}

/** The username created last in this list: known once the form closed and the list grew, never on a refusal. */
export function useCreatedUser({ showCreateUser, formLoading, totalUsers, newUsername }: CreateFormState) {
  const pending = useRef<{ username: string; total: number } | null>(null);
  const [created, setCreated] = useState<string | null>(null);

  useEffect(() => {
    if (showCreateUser || !pending.current) return;
    const { username, total } = pending.current;
    if (totalUsers > total) setCreated(username);
    else if (formLoading) return;
    pending.current = null;
  }, [showCreateUser, formLoading, totalUsers]);

  return {
    created,
    submitted: () => { pending.current = { username: newUsername.trim(), total: totalUsers }; },
    // A request already under way still reports its user: closing the form does not take it back.
    closed: () => { if (!formLoading) pending.current = null; },
    dismiss: () => setCreated(null),
  };
}
