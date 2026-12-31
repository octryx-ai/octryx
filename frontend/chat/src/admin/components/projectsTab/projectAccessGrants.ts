import { draftsFromPayload } from "./projectAccessDrafts";
import type {
  AdminProjectAccessGroup,
  AdminProjectAccessPayload,
  AdminProjectAccessRole,
  AdminProjectAccessUser,
} from "../../types/projectQualityTypes.access";

// A grant can name a user, role or group the server no longer offers for new grants. It then keeps the facts of the
// grant itself, so its row never looks like an empty picker.
export function accessUsersById(payload: AdminProjectAccessPayload): Record<string, AdminProjectAccessUser> {
  const users: Record<string, AdminProjectAccessUser> = {};
  for (const { user_id: id, username, email, display_name, is_active } of payload.assignments) {
    users[id] = { id, username: username || id, email, display_name, is_active, roles: [], groups: [] };
  }
  for (const user of payload.available_users) users[user.id] = user;
  return users;
}

export function grantedRole(payload: AdminProjectAccessPayload, id: string): AdminProjectAccessRole | null {
  const offered = payload.available_roles.find((item) => item.id === id);
  if (offered) return offered;
  const grant = payload.role_assignments?.find((item) => item.role_id === id);
  return grant ? { id, name: grant.role || id, description: "" } : null;
}

export function grantedGroup(payload: AdminProjectAccessPayload, id: string): AdminProjectAccessGroup | null {
  const offered = payload.available_groups.find((item) => item.id === id);
  if (offered) return offered;
  const grant = payload.group_assignments?.find((item) => item.group_id === id);
  return grant ? { id, name: grant.name || id, description: grant.description, is_active: grant.is_active } : null;
}

// Who holds a workspace role by the saved grants, and where each one comes from. The sources are listed side by side,
// never merged into one role: the server decides how they combine.

export type PersonAccess = { user: AdminProjectAccessUser; direct: string[]; inherited: string[] };

export function personAccessRows(payload: AdminProjectAccessPayload): PersonAccess[] {
  const grants = draftsFromPayload(payload);
  const direct = new Map(grants.direct.map((row) => [row.user_id, row.project_roles]));
  const roles = grants.roles.map((row) => ({ name: grantedRole(payload, row.role_id)?.name, given: row.project_roles }));
  const groups = (payload.group_assignments_supported ? grants.groups : [])
    .map((row) => ({ group: grantedGroup(payload, row.group_id), given: row.project_roles }))
    .filter(({ group }) => group?.is_active);
  return Object.values(accessUsersById(payload))
    .map((user) => ({
      user,
      direct: direct.get(user.id) ?? [],
      inherited: [
        ...roles.filter(({ name }) => name && user.roles.includes(name))
          .map(({ name, given }) => `${given.join(", ")} via global role ${name}`),
        ...groups.filter(({ group }) => group && user.groups.includes(group.name))
          .map(({ group, given }) => `${given.join(", ")} via group ${group?.name}`),
      ],
    }))
    .filter((row) => row.direct.length > 0 || row.inherited.length > 0);
}
