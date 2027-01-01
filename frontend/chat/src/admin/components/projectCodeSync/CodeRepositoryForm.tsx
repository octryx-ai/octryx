import type { Dispatch, FormEvent, SetStateAction } from "react";

import { InstalledConnectorsNotice } from "../../../features/connectors/InstalledConnectorsNotice";
import { installedOptions, isOffered, useInstalledConnectors, withStoredOption, type InstalledConnectorsState } from "../../../features/connectors/installedConnectors";
import { FormSelectField, FormTextField, FormToggleRow, type FieldOption } from "./CodeRepositoryFields";

type CodeRepositoryFormProps = {
  handleSaveProjectCodeRepository: (event: FormEvent) => Promise<void>;
  projectCodeRepositoryName: string;
  setProjectCodeRepositoryName: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryRoot: string;
  setProjectCodeRepositoryRoot: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryProvider: string;
  setProjectCodeRepositoryProvider: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryBranch: string;
  setProjectCodeRepositoryBranch: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryRemoteUrl: string;
  setProjectCodeRepositoryRemoteUrl: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryDescription: string;
  setProjectCodeRepositoryDescription: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryIndexBackend: string;
  setProjectCodeRepositoryIndexBackend: Dispatch<SetStateAction<string>>;
  projectCodeRepositorySemanticBackend: string;
  setProjectCodeRepositorySemanticBackend: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryStructureBackend: string;
  setProjectCodeRepositoryStructureBackend: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryGraphBackend: string;
  setProjectCodeRepositoryGraphBackend: Dispatch<SetStateAction<string>>;
  projectCodeRepositoryActive: boolean;
  setProjectCodeRepositoryActive: Dispatch<SetStateAction<boolean>>;
  projectCodeRepositoryLoading: boolean;
  editingProjectCodeRepositoryId: string | null;
  resetProjectCodeRepositoryForm: () => void;
};

const LOCAL_OPTION: FieldOption = ["local", "Local"];
// The remote providers this form supports; each is offered only when its connector is installed.
const REMOTE_OPTIONS: FieldOption[] = [["github", "GitHub"], ["bitbucket", "Bitbucket"]];
const INDEX_OPTIONS: FieldOption[] = [["auto", "Auto"], ["zoekt", "Zoekt"], ["ripgrep", "Ripgrep fallback"]];
const SEMANTIC_OPTIONS: FieldOption[] = [["auto", "Auto"], ["lsp", "LSP"], ["regex", "Regex fallback"]];
const STRUCTURE_OPTIONS: FieldOption[] = [["auto", "Auto"], ["tree-sitter", "Tree-sitter"], ["regex", "Regex fallback"]];
const GRAPH_OPTIONS: FieldOption[] = [["disabled", "Disabled"], ["auto", "Auto"], ["code_graph", "Native graph"]];

type ProviderChoice = { installed: InstalledConnectorsState; offered: FieldOption[]; blocked: boolean };

function CodeRepositoryFieldGrid({ installed, offered, blocked, ...props }: CodeRepositoryFormProps & ProviderChoice) {
  const providers = withStoredOption(offered, props.projectCodeRepositoryProvider, installed.status);
  return (
    <div className="admin-form-grid">
      <FormTextField id="project-code-repo-name" label="Repository name" value={props.projectCodeRepositoryName}
        onChange={props.setProjectCodeRepositoryName} placeholder="backend-service" />
      <FormTextField id="project-code-repo-root" label="Repo root" value={props.projectCodeRepositoryRoot}
        onChange={props.setProjectCodeRepositoryRoot} placeholder="/workspace/backend" />
      <FormSelectField id="project-code-repo-provider" label="Provider" value={props.projectCodeRepositoryProvider}
        onChange={props.setProjectCodeRepositoryProvider} options={providers} />
      <InstalledConnectorsNotice installed={installed} blocked={blocked} none={offered.length === 1} />
      <FormTextField id="project-code-repo-branch" label="Default branch" value={props.projectCodeRepositoryBranch}
        onChange={props.setProjectCodeRepositoryBranch} placeholder="main" />
      <FormTextField id="project-code-repo-remote" label="Remote URL" value={props.projectCodeRepositoryRemoteUrl}
        onChange={props.setProjectCodeRepositoryRemoteUrl} placeholder="https://git.example.com/org/repo.git" />
      <FormTextField id="project-code-repo-desc" label="Description" value={props.projectCodeRepositoryDescription}
        onChange={props.setProjectCodeRepositoryDescription} placeholder="Primary API codebase" />
      <FormSelectField id="project-code-repo-index" label="Search backend" value={props.projectCodeRepositoryIndexBackend}
        onChange={props.setProjectCodeRepositoryIndexBackend} options={INDEX_OPTIONS} />
      <FormSelectField id="project-code-repo-semantic" label="Semantic backend"
        value={props.projectCodeRepositorySemanticBackend} onChange={props.setProjectCodeRepositorySemanticBackend}
        options={SEMANTIC_OPTIONS} />
      <FormSelectField id="project-code-repo-structure" label="Structure backend"
        value={props.projectCodeRepositoryStructureBackend} onChange={props.setProjectCodeRepositoryStructureBackend}
        options={STRUCTURE_OPTIONS} />
      <FormSelectField id="project-code-repo-graph" label="Graph backend" value={props.projectCodeRepositoryGraphBackend}
        onChange={props.setProjectCodeRepositoryGraphBackend} options={GRAPH_OPTIONS} />
    </div>
  );
}

export function CodeRepositoryForm(props: CodeRepositoryFormProps) {
  const {
    handleSaveProjectCodeRepository,
    projectCodeRepositoryActive,
    setProjectCodeRepositoryActive,
    projectCodeRepositoryLoading,
    editingProjectCodeRepositoryId,
    resetProjectCodeRepositoryForm,
  } = props;
  const installed = useInstalledConnectors();
  const offered = [LOCAL_OPTION, ...installedOptions(REMOTE_OPTIONS, installed.native)];
  const blocked = !isOffered(offered, props.projectCodeRepositoryProvider);
  const submit = (event: FormEvent) => {
    if (blocked) event.preventDefault();
    else void handleSaveProjectCodeRepository(event);
  };
  return (
    <form
      className="admin-modal__stack"
      onSubmit={submit}
    >
      <CodeRepositoryFieldGrid {...props} installed={installed} offered={offered} blocked={blocked} />
      <FormToggleRow
        on={projectCodeRepositoryActive}
        title={projectCodeRepositoryActive ? "Repository active" : "Repository inactive"}
        text="Inactive repositories stay configured but are ignored for operational indexing."
        ariaLabel="Toggle code repository activity"
        onToggle={() => setProjectCodeRepositoryActive((value) => !value)}
      />
      <div className="admin-form-help">
        Recommended production path: Zoekt for search, Tree-sitter for
        structure and the native code graph for context.
      </div>
      <div className="admin-panel__form-actions">
        <button
          type="submit"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={projectCodeRepositoryLoading || blocked}
        >
          {projectCodeRepositoryLoading
            ? "Saving…"
            : editingProjectCodeRepositoryId
              ? "Save Code Repository"
              : "Add Code Repository"}
        </button>
        {editingProjectCodeRepositoryId && (
          <button
            type="button"
            className="admin-panel__action-btn"
            onClick={() => resetProjectCodeRepositoryForm()}
          >
            Cancel Edit
          </button>
        )}
      </div>
    </form>
  );
}
