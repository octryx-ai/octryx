// Loading and saving of a workspace's Access section, on top of the state useProjectAccess holds.
import { useEffect, useRef, useState } from "react";

import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import type { AdminProjectAccessPayload } from "../../types/projectQualityTypes.access";
import { accessSavePayload, draftsFromPayload, type AccessDrafts } from "./projectAccessDrafts";


const EMPTY_DRAFTS: AccessDrafts = { direct: [], groups: [], roles: [] };

// The section's state and the counter that tells the latest request from the ones whose answers are dropped.
function useProjectAccessFields() {
  const [payload, setPayload] = useState<AdminProjectAccessPayload | null>(null);
  const [drafts, setDrafts] = useState<AccessDrafts>(EMPTY_DRAFTS);
  const [loading, setLoading] = useState(false);
  const [saving, setSaving] = useState(false);
  const [saved, setSaved] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const latestRequest = useRef(0);

  const applyPayload = (next: AdminProjectAccessPayload) => {
    setPayload(next);
    setDrafts(draftsFromPayload(next));
  };

  const clearPayload = () => {
    setPayload(null);
    setDrafts(EMPTY_DRAFTS);
  };

  // Starts a request and returns whether it is still the one whose answer counts.
  const beginRequest = () => {
    const request = ++latestRequest.current;
    setError(null);
    setSaved(false);
    return () => request === latestRequest.current;
  };

  // Every answer still under way is dropped when it arrives.
  const dropRequests = () => {
    latestRequest.current += 1;
  };

  return {
    payload, drafts, loading, saving, saved, error,
    setDrafts, setLoading, setSaving, setSaved, setError,
    applyPayload, clearPayload, beginRequest, dropRequests,
  };
}

const statusOf = (error: unknown) => (error as { status?: number } | null)?.status ?? 0;
const reasonOf = (error: unknown) => (error instanceof Error && error.message) || "The request failed.";

// Only a 4xx answer proves that nothing was stored; after a lost answer or a server error the save may have happened.
function saveProblem(error: unknown, workspaceName: string): string {
  const status = statusOf(error);
  if (status >= 400 && status < 500) return `Access for ${workspaceName} was not saved: ${reasonOf(error)}`;
  return `It is not known whether access for ${workspaceName} was saved. Refresh to see what is stored. (${reasonOf(error)})`;
}

export function useProjectAccessRequests(
  projectId: string,
  workspaceName: string,
  readJson: ReadJsonFn,
) {
  const fields = useProjectAccessFields();
  const accessUrl = `/admin/chat/api/panel/projects/${encodeURIComponent(projectId)}/access`;
  const { payload, drafts, loading, saving, setLoading, setSaving, setSaved, setError } = fields;
  const { applyPayload, clearPayload, beginRequest, dropRequests } = fields;

  const loadAccess = async () => {
    if (!projectId || saving) return;
    const isCurrent = beginRequest();
    setLoading(true);
    try {
      const next = await readJson<AdminProjectAccessPayload>(accessUrl);
      if (isCurrent()) applyPayload(next);
    } catch (loadError) {
      if (!isCurrent()) return;
      // Refused or gone: what was read before may no longer be shown or edited.
      if ([401, 403, 404].includes(statusOf(loadError))) clearPayload();
      setError(`Access for ${workspaceName} could not be loaded: ${reasonOf(loadError)}`);
    } finally {
      if (isCurrent()) setLoading(false);
    }
  };

  const saveAccess = async () => {
    if (!projectId || !payload || loading || saving) return;
    const isCurrent = beginRequest();
    setSaving(true);
    try {
      const next = await readJson<AdminProjectAccessPayload>(accessUrl, {
        method: "PUT",
        headers: payload.revision ? { "If-Match": `"${payload.revision}"` } : {},
        body: JSON.stringify(accessSavePayload(drafts)),
      });
      if (!isCurrent()) return;
      applyPayload(next);
      setSaved(true);
    } catch (saveError) {
      if (isCurrent()) setError(saveProblem(saveError, workspaceName));
    } finally {
      if (isCurrent()) setSaving(false);
    }
  };

  useEffect(() => {
    void loadAccess();
    return dropRequests;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projectId]);

  return { payload, drafts, loading, saving, saved: fields.saved, error: fields.error, setDrafts: fields.setDrafts, loadAccess, saveAccess };
}
