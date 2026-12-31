import { useCallback, useContext, useState, type ReactNode } from "react";
import { SlotOutlet } from "../../foundry/registry";
import { OpenWorkspaceHome, WorkspaceHomeContext, workspaceHref } from "../../features/extensions/workspaceHomeContext";
import { workspaceSectionHref } from "../../features/projectsTab/workspaceSettingsLink";
import { useLocale } from "../../i18n/index";
import type { ChatState } from "../../types";
import { WorkspaceConversations } from "./recentConversations";
import { WorkspaceGlyph } from "./WorkspaceGlyph";
import { WorkspaceHomeDialog } from "./WorkspaceHomeDialog";
import { workspaceWords, type WorkspaceWords } from "./workspaceWords";

function requestedHome() {
  const params = new URLSearchParams(window.location?.search);
  return params.get("workspace_home") === "1" ? params.get("workspace_id") || "" : null;
}

function CopyHomeLink({ id, words }: { id: string; words: WorkspaceWords }) {
  const [result, setResult] = useState<"" | "copied" | "manual">("");
  const href = workspaceHref(id, { workspace_home: "1" });
  async function copy() {
    try {
      await navigator.clipboard.writeText(new URL(href, window.location.origin).href);
      setResult("copied");
    } catch {
      setResult("manual");
    }
  }
  return <div className="workspace-home__copy">
    <span role="status">{result === "copied" ? words.linkCopied : result === "manual" ? words.copyManually : ""}</span>
    {result === "manual" ? <a href={href}>{words.home}</a> : null}
    <button type="button" className="workspace-home__icon-button" aria-label={words.copyLink} title={words.copyLink} onClick={copy}>
      <WorkspaceGlyph className="workspace-home__glyph"
        path="M7 9.5a2.5 2.5 0 0 0 3.5 0l2.5-2.5a2.5 2.5 0 0 0-3.5-3.5l-.8.8M9 6.5a2.5 2.5 0 0 0-3.5 0L3 9a2.5 2.5 0 0 0 3.5 3.5l.8-.8" />
    </button>
  </div>;
}

export function WorkspaceHome({ state, admin, canReadWork, children }: {
  state: ChatState | null; admin: boolean; canReadWork: boolean; children: ReactNode;
}) {
  const registry = useContext(WorkspaceHomeContext);
  const words = workspaceWords(useLocale());
  const [id, show] = useState(requestedHome);
  const groups = state?.activeThreadGroups;
  const conversationsOf = useCallback((workspaceId: string) =>
    (groups ?? []).filter((group) => group.projectId === workspaceId).flatMap((group) => group.sessions), [groups]);
  const project = state?.projects?.find((p) => p.id === id && p.is_active !== false);
  const close = () => {
    show(null);
    const url = new URL(window.location.href);
    if (url.searchParams.has("workspace_home")) {
      url.searchParams.delete("workspace_home");
      window.history.replaceState(window.history.state, "", url);
    }
  };
  // The server's total: the loaded rows can be only the first page.
  const total = groups?.find((group) => group.projectId === id)?.totalThreadCount;
  const kind = project?.private ? words.privateWorkspace : words.sharedWorkspace;
  const title = project?.name ?? words.unavailable;
  return <OpenWorkspaceHome.Provider value={show}>
    <WorkspaceConversations.Provider value={groups ? conversationsOf : null}>{children}</WorkspaceConversations.Provider>
    {id !== null && state && <WorkspaceHomeDialog title={title} closeLabel={words.close(title)} onClose={close}
      subtitle={project ? typeof total === "number" ? `${kind} · ${words.conversationCount(total)}` : kind : undefined}
      actions={project ? <CopyHomeLink key={id} id={id} words={words} /> : null}>
      {project ? <div className="workspace-home">
        <nav aria-label={words.shortcuts}>
          <a href={workspaceHref(id, { area: "knowledge", tab: "knowledgeLibrary" })}>{words.knowledge}</a>
          {canReadWork && <a href={workspaceHref(id, { area: "work", work_view: "table" })}>{words.workItems}</a>}
          <a href={workspaceHref(id, { area: "agents" })}>{words.agents}</a>
          {admin && !project.private && <a href={workspaceSectionHref(id, "overview")}>{words.settings}</a>}
        </nav>
        {registry && <SlotOutlet key={JSON.stringify([state.currentUser?.id, id, canReadWork])} registry={registry} context={{
          workspaceId: id, surface: "desktop", capabilities: canReadWork ? ["work.read"] : [],
        }} value={{ conversations: conversationsOf(id) }} />}
      </div> : <p className="workspace-home__error" role="alert">{words.noAccess}</p>}
    </WorkspaceHomeDialog>}
  </OpenWorkspaceHome.Provider>;
}
