import type { ListSpec } from "../../../foundry/contracts";
import { StandardList } from "../../../foundry/StandardList";
import type { AdminProjectAccessPayload, AdminProjectAccessUser } from "../../types/projectQualityTypes.access";
import { personAccessRows, type PersonAccess } from "./projectAccessGrants";

const nameOf = (user: AdminProjectAccessUser) => user.display_name || user.username;

const LIST: ListSpec<PersonAccess> = {
  title: "Saved grants per person",
  empty: "No listed person holds a workspace role.",
  keyOf: (row) => row.user.id,
  searchLabel: "Search people or grants",
  searchText: ({ user, direct, inherited }) => [nameOf(user), user.username, user.email, ...direct, ...inherited].join(" "),
  columns: [
    { id: "person", label: "Person", cell: ({ user }) => `${nameOf(user)}${user.is_active ? "" : " · inactive"}` },
    { id: "direct", label: "Direct", cell: ({ direct }) => direct.join(", ") || "None" },
    {
      id: "inherited",
      label: "Inherited",
      cell: ({ inherited }) => inherited.length ? inherited.map((source) => <div key={source}>{source}</div>) : "None",
    },
  ],
};

export function EffectiveAccess({ payload }: { payload: AdminProjectAccessPayload }) {
  const rows = personAccessRows(payload);
  return (
    <details className="project-access__card">
      <summary>Who has a role here, and why ({rows.length})</summary>
      <p className="admin-panel__hint">
        Unsaved changes are not included. Removing a direct grant does not remove inherited roles; change those in the
        global role or group rows below.
      </p>
      <StandardList spec={LIST} rows={rows} />
    </details>
  );
}
