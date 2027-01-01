import { isCreatedUser } from "./useCreatedUser";
// What the user list says after "Create user": who was created, and whether the current filters hide the new row.

import type { AdminUserRow } from "./identityTypes";

export function CreatedUserNotice({ created, users, onClearFilters }: {
  created: string | null;
  users: AdminUserRow[];
  onClearFilters: () => void;
}) {
  if (!created) return null;
  const hidden = !users.some((user) => isCreatedUser(user, created));
  return (
    <div className="admin-users__created" role="status" data-testid="user-created">
      <span>User {created} created.{hidden ? " The new row is hidden by the current filters." : ""}</span>
      {hidden ? (
        <button type="button" className="admin-panel__action-btn" onClick={onClearFilters}>Clear filters</button>
      ) : null}
    </div>
  );
}
