// GitHub repositories of the GitHub connector: list them and create a new one.
import type { GitHubConnectorRepository } from "../../features/governance/adminPanelTypes.usersProviders";
import type { UseAdminConnectorManagementArgs } from "./useAdminConnectorManagement.types";

type GithubRepositoryDeps = Pick<
  UseAdminConnectorManagementArgs,
  | "readJson"
  | "setGithubConnectorRepositories"
  | "setGithubConnectorRepositoriesLoading"
  | "setGithubConnectorRepoCreateLoading"
  | "setGithubConnectorRepoError"
  | "githubConnectorRepoForm"
  | "setGithubConnectorRepoForm"
>;

/** Empty optional fields are left out; the project is sent only when the repository is registered. */
function repositoryCreateBody(form: GithubRepositoryDeps["githubConnectorRepoForm"]) {
  return {
    ...form,
    owner: form.owner.trim() || undefined,
    local_path: form.local_path.trim() || undefined,
    project_id:
      form.register_code_repository && form.project_id
        ? form.project_id
        : undefined,
  };
}

export function githubConnectorRepositoryActions({
  readJson,
  setGithubConnectorRepositories,
  setGithubConnectorRepositoriesLoading,
  setGithubConnectorRepoCreateLoading,
  setGithubConnectorRepoError,
  githubConnectorRepoForm,
  setGithubConnectorRepoForm,
}: GithubRepositoryDeps) {
  const handleLoadGithubConnectorRepositories = async () => {
    setGithubConnectorRepositoriesLoading(true);
    setGithubConnectorRepoError(null);
    try {
      const payload = await readJson<{ items: GitHubConnectorRepository[] }>(
        "/admin/chat/api/panel/connectors/github/repositories",
      );
      setGithubConnectorRepositories(payload.items || []);
    } catch (err) {
      setGithubConnectorRepoError(
        err instanceof Error
          ? err.message
          : "Failed to load GitHub repositories",
      );
    } finally {
      setGithubConnectorRepositoriesLoading(false);
    }
  };

  const handleCreateGithubConnectorRepository = async () => {
    setGithubConnectorRepoCreateLoading(true);
    setGithubConnectorRepoError(null);
    try {
      await readJson("/admin/chat/api/panel/connectors/github/repositories", {
        method: "POST",
        body: JSON.stringify(repositoryCreateBody(githubConnectorRepoForm)),
      });
      setGithubConnectorRepoForm((prev) => ({
        ...prev,
        name: "",
        description: "",
        local_path: "",
      }));
      await handleLoadGithubConnectorRepositories();
    } catch (err) {
      setGithubConnectorRepoError(
        err instanceof Error
          ? err.message
          : "Failed to create GitHub repository",
      );
    } finally {
      setGithubConnectorRepoCreateLoading(false);
    }
  };

  return { handleLoadGithubConnectorRepositories, handleCreateGithubConnectorRepository };
}
