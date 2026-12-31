import type { ProviderKnowledge } from "../knowledgeTypes";
import { gitFieldsFromScope, gitRepositoryScope, gitScopeSummary } from "../../workspaceKnowledge/gitRepositoryScope";

const knowledge: ProviderKnowledge = {
  kind: "git_repository", position: 10, label: "Git repository", pinnable: false,
  nouns: ["file", "files"], nounsDe: ["Datei", "Dateien"],
  hint: "The connector reads one public github.com repository, or a bitbucket.org repository with the Workspace's "
      + "Bitbucket Cloud connection, at the ref: a branch or tag is resolved to a commit "
      + "at every run and the run report records it; a full commit sha pins the content. Only the files the include "
      + "globs select (all files without them) and the exclude globs do not drop are synced, within the file count "
      + "and per-file size limits; binary files are skipped.",
  initial: (scope, connector) => ({ ...gitFieldsFromScope(scope), connectionId: connector.connection_id ?? scope.connection_id ?? "" }),
  stored(scope, connector) {
    const id = connector.connection_id ?? scope.connection_id;
    return {
      ...(id ? { connection_id: id } : {}),
      fetch_mode: "remote_git", repository_url: scope.remote ?? "", ref: scope.ref ?? "",
      include_globs: scope.include_globs ?? null, exclude_globs: scope.exclude_globs ?? null,
      max_files: scope.max_files ?? null, max_file_bytes: scope.max_file_bytes ?? null,
    };
  },
  validate: gitRepositoryScope,
  summary(scope, german) {
    const { repository, ref } = gitScopeSummary(scope);
    return [repository, ref ? (german ? `(${ref})` : `at ${ref}`) : ""].filter(Boolean).join(" ");
  },
};
export default knowledge;
