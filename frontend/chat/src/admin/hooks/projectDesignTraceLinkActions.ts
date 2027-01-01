// Project design trace link actions: create and delete links between design artifacts and delivery targets.
import type { FormEvent } from "react";
import type { AdminDesignTraceLink, AdminDesignTraceability } from "../types/projectQualityTypes.design";
import type { AdminProjectQuality } from "../types/projectQualityTypes";
import type { UseAdminProjectDesignTraceArgs } from "./useAdminProjectDesignTrace.types";

// The request body of a new link; an incomplete form is refused before any request.
function traceLinkPayload(args: UseAdminProjectDesignTraceArgs) {
  if (!args.projectDesignTraceArtifactId) {
    throw new Error("Select a design artifact");
  }
  const title = args.projectDesignTraceTitle.trim();
  if (!title) {
    throw new Error("Trace title is required");
  }
  return {
    artifact_id: args.projectDesignTraceArtifactId,
    target_type: args.projectDesignTraceTargetType,
    target_id: args.projectDesignTraceTargetId.trim() || null,
    title,
    status: args.projectDesignTraceStatus,
    url: args.projectDesignTraceUrl.trim() || null,
    metadata_json: {},
  };
}

// Reads the project's traceability again and puts it on the project in the list and in the open panel.
async function refreshTraceability(
  args: UseAdminProjectDesignTraceArgs,
  projectId: AdminProjectQuality["id"],
) {
  const traceability = await args.readJson<AdminDesignTraceability>(
    `/admin/chat/api/panel/projects/${projectId}/design-traceability`,
  );
  const applyToProject = (project: AdminProjectQuality): AdminProjectQuality =>
    project.id === projectId
      ? { ...project, design_traceability: traceability }
      : project;
  args.setAdminProjects((prev) => prev.map(applyToProject));
  args.setConfiguringProjectQuality((prev) =>
    prev ? applyToProject(prev) : prev,
  );
}

// Runs one change with the panel's loading and error state around it.
async function runTraceLinkChange(
  args: UseAdminProjectDesignTraceArgs,
  fallbackError: string,
  change: () => Promise<void>,
) {
  args.setProjectQualityLoading(true);
  args.setProjectQualityError(null);
  try {
    await change();
  } catch (error) {
    args.setProjectQualityError(
      error instanceof Error ? error.message : fallbackError,
    );
  } finally {
    args.setProjectQualityLoading(false);
  }
}

export function createProjectDesignTraceLinkActions(
  args: UseAdminProjectDesignTraceArgs,
) {
  const { readJson, configuringProjectQuality, resetProjectDesignTraceForm } = args;

  const handleCreateProjectDesignTraceLink = async (event: FormEvent) => {
    event.preventDefault();
    if (!configuringProjectQuality) return;
    await runTraceLinkChange(args, "Failed to create design trace link", async () => {
      const payload = traceLinkPayload(args);
      await readJson<AdminDesignTraceLink>(
        `/admin/chat/api/panel/projects/${configuringProjectQuality.id}/design-trace-links`,
        {
          method: "POST",
          body: JSON.stringify(payload),
        },
      );
      await refreshTraceability(args, configuringProjectQuality.id);
      resetProjectDesignTraceForm();
    });
  };

  const handleDeleteProjectDesignTraceLink = async (
    link: AdminDesignTraceLink,
  ) => {
    if (!configuringProjectQuality) return;
    if (!window.confirm(`Delete trace link "${link.title}"?`)) return;
    await runTraceLinkChange(args, "Failed to delete design trace link", async () => {
      await readJson(
        `/admin/chat/api/panel/projects/${configuringProjectQuality.id}/design-trace-links/${link.id}`,
        { method: "DELETE" },
      );
      await refreshTraceability(args, configuringProjectQuality.id);
    });
  };

  return { handleCreateProjectDesignTraceLink, handleDeleteProjectDesignTraceLink };
}
