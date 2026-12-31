// The state of a workspace's Access section: the loaded payload, the editable drafts per kind (direct users, groups,
// global roles), loading, saving and the last error.
import { useMemo, type Dispatch, type SetStateAction } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import type { AdminProjectAccessUser } from "../../types/projectQualityTypes.access";
import { accessUsersById } from "./projectAccessGrants";
import {
  DEFAULT_PROJECT_ROLE,
  accessSavePayload,
  draftsFromPayload,
  newDraftKey,
  type AccessDrafts,
} from "./projectAccessDrafts";
import { useProjectAccessRequests } from "./projectAccessRequests";

export type DraftKind = keyof AccessDrafts;

function idOf(kind: DraftKind, row: Record<string, unknown>): string {
  const field = kind === "direct" ? "user_id" : kind === "groups" ? "group_id" : "role_id";
  return String(row[field] || "");
}

// The ids already chosen in the other rows of a kind, so each picker offers only the rest.
function usedIdsOf(drafts: AccessDrafts, kind: DraftKind, ignoreRowKey: string) {
  return new Set(
    (drafts[kind] as Array<Record<string, unknown>>)
      .filter((row) => row.key !== ignoreRowKey)
      .map((row) => idOf(kind, row))
      .filter(Boolean),
  );
}

// Edit, remove and add draft rows of one kind; a new row holds the default workspace role.
function draftRowActions(setDrafts: Dispatch<SetStateAction<AccessDrafts>>) {
  const updateRow = <K extends DraftKind>(kind: K, rowKey: string, patch: Partial<AccessDrafts[K][number]>) =>
    setDrafts((current) => ({
      ...current,
      [kind]: (current[kind] as Array<{ key: string }>).map((row) =>
        row.key === rowKey ? { ...row, ...patch } : row,
      ),
    }));

  const removeRow = (kind: DraftKind, rowKey: string) =>
    setDrafts((current) => ({
      ...current,
      [kind]: (current[kind] as Array<{ key: string }>).filter((row) => row.key !== rowKey),
    }));

  const addRow = (kind: DraftKind) =>
    setDrafts((current) => {
      const base = { key: newDraftKey(kind), project_roles: [DEFAULT_PROJECT_ROLE] };
      if (kind === "direct") return { ...current, direct: [...current.direct, { ...base, user_id: "" }] };
      if (kind === "groups") return { ...current, groups: [...current.groups, { ...base, group_id: "" }] };
      return { ...current, roles: [...current.roles, { ...base, role_id: "" }] };
    });

  return { updateRow, removeRow, addRow };
}

const savedForm = (drafts: AccessDrafts) => JSON.stringify(accessSavePayload(drafts));

// One mount serves one workspace: the caller keys the component by the workspace id, so no draft of one workspace can
// be saved to another. Answers that arrive after unmounting, or after a newer request, are dropped.
export function useProjectAccess(projectId: string, workspaceName: string, readJson: ReadJsonFn) {
  const { payload, drafts, loading, saving, saved, error, setDrafts, loadAccess, saveAccess } =
    useProjectAccessRequests(projectId, workspaceName, readJson);

  const userById = useMemo<Record<string, AdminProjectAccessUser>>(
    () => (payload ? accessUsersById(payload) : {}),
    [payload],
  );
  const dirty = useMemo(
    () => payload !== null && savedForm(drafts) !== savedForm(draftsFromPayload(payload)),
    [payload, drafts],
  );

  const usedIds = (kind: DraftKind, ignoreRowKey: string) => usedIdsOf(drafts, kind, ignoreRowKey);

  const { updateRow, removeRow, addRow } = draftRowActions(setDrafts);

  return {
    payload, drafts, loading, saving, saved, dirty, error, userById, usedIds,
    loadAccess, updateRow, removeRow, addRow, saveAccess,
  };
}

export type ProjectAccessState = ReturnType<typeof useProjectAccess>;
