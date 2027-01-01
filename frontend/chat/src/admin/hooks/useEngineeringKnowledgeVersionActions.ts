// Engineering Knowledge version actions: publish, reject and assign one pack version, then refresh the packs.
import { useCallback } from "react";
import type { Dispatch, SetStateAction } from "react";

import type { ReadJsonFn } from "./useAdminTabLoader.types";

type VersionActionsArgs = {
  readJson: ReadJsonFn;
  refreshEngineeringKnowledgePacks: () => Promise<void>;
  setEngineeringKnowledgeBusy: Dispatch<SetStateAction<boolean>>;
  setEngineeringKnowledgeError: Dispatch<SetStateAction<string | null>>;
};

type VersionRequest = {
  versionId: string;
  action: "publish" | "reject" | "assignments";
  body?: Record<string, unknown>;
  failureText: string;
};

// Posts one version action with the shared busy and error state, then refreshes the packs.
function useVersionRequest({
  readJson,
  refreshEngineeringKnowledgePacks,
  setEngineeringKnowledgeBusy,
  setEngineeringKnowledgeError,
}: VersionActionsArgs) {
  return useCallback(
    async ({ versionId, action, body, failureText }: VersionRequest) => {
      setEngineeringKnowledgeBusy(true);
      setEngineeringKnowledgeError(null);
      try {
        await readJson(
          `/admin/chat/api/panel/engineering-knowledge/versions/${encodeURIComponent(versionId)}/${action}`,
          body ? { method: "POST", body: JSON.stringify(body) } : { method: "POST" },
        );
        await refreshEngineeringKnowledgePacks();
      } catch (error) {
        setEngineeringKnowledgeError(
          error instanceof Error ? error.message : failureText,
        );
      } finally {
        setEngineeringKnowledgeBusy(false);
      }
    },
    [readJson, refreshEngineeringKnowledgePacks, setEngineeringKnowledgeBusy, setEngineeringKnowledgeError],
  );
}

export function useEngineeringKnowledgeVersionActions(args: VersionActionsArgs) {
  const requestVersionAction = useVersionRequest(args);

  const handlePublishEngineeringKnowledgeVersion = useCallback(
    (versionId: string) =>
      requestVersionAction({ versionId, action: "publish", failureText: "Engineering pack publish failed" }),
    [requestVersionAction],
  );

  const handleRejectEngineeringKnowledgeVersion = useCallback(
    async (versionId: string) => {
      const reason =
        window.prompt("Reason for rejecting this Engineering Pack version?") ||
        "";
      await requestVersionAction({
        versionId,
        action: "reject",
        body: { reason },
        failureText: "Engineering pack rejection failed",
      });
    },
    [requestVersionAction],
  );

  const handleAssignEngineeringKnowledgeVersion = useCallback(
    (versionId: string) =>
      requestVersionAction({
        versionId,
        action: "assignments",
        body: {
          scope_type: "global",
          assignment_policy: {
            resolution: "automatic",
            manual_user_selection: false,
          },
        },
        failureText: "Engineering pack assignment failed",
      }),
    [requestVersionAction],
  );

  return {
    handleAssignEngineeringKnowledgeVersion,
    handlePublishEngineeringKnowledgeVersion,
    handleRejectEngineeringKnowledgeVersion,
  };
}
