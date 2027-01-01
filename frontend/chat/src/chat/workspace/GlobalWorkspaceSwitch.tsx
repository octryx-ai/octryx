import { useContext, useEffect, useId } from "react";
import { OpenWorkspaceHome } from "../../features/extensions/workspaceHomeContext";
import { publishActiveWorkspaceName } from "../../features/workspace/activeWorkspaceName";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { confirmWorkspaceChange } from "../../features/workspace/workspaceDraft";
import { useLocale } from "../../i18n/index";
import { workspaceInitials, workspaceSwitchLabel } from "./globalWorkspaceModel";
import { useWorkspaceMenu } from "./useWorkspaceMenu";
import { WorkspaceGlyph } from "./WorkspaceGlyph";
import { WorkspaceMenu, type WorkspaceOption } from "./WorkspaceMenu";
import { workspaceWords } from "./workspaceWords";

// The one Workspace switch of the app: every area reads the same active Workspace (useActiveWorkspace), and
// `workspace_id` in the address moves it along. `allowGlobal` (administrators) also offers no Workspace at all.
export function GlobalWorkspaceSwitch({ projects, fallbackWorkspaceId, variant = "rail", allowGlobal = false }: {
  projects: WorkspaceOption[];
  fallbackWorkspaceId?: string | null;
  variant?: "rail" | "compact";
  allowGlobal?: boolean;
}) {
  const [workspaceId, setWorkspaceId] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const { open, setOpen, close, rootRef, buttonRef, ...menu } = useWorkspaceMenu();
  const showHome = useContext(OpenWorkspaceHome);
  const locale = useLocale();
  const words = workspaceWords(locale);
  const menuId = useId();
  const current = projects.find((project) => project.id === workspaceId) ?? null;
  const initials = workspaceInitials(current?.name ?? null);
  const accessibleName = current ? workspaceSwitchLabel(`${initials} ${current.name}`, locale) : workspaceSwitchLabel(null, locale);
  const label = workspaceSwitchLabel(current?.name ?? null, locale);
  // The sidebar tooltip keeps the full context when the switch truncates a long name.
  useEffect(() => { publishActiveWorkspaceName(current?.name ?? ""); }, [current?.name]);

  if (!projects.length) return null;
  return (
    <div ref={rootRef} className={`global-workspace global-workspace--${variant}`} data-testid="global-workspace-switch">
      <button ref={buttonRef} type="button" className="global-workspace__button" aria-haspopup="menu" aria-expanded={open}
        aria-controls={menuId} aria-label={accessibleName} title={label} data-tooltip={label} onClick={() => setOpen((value) => !value)}>
        <span className="global-workspace__initials" aria-hidden="true">{initials}</span>{" "}
        <span className="global-workspace__name">{current?.name ?? words.noWorkspace}</span>
        {variant === "rail" ? <WorkspaceGlyph className="global-workspace__chevron" path="m4 6 4 4 4-4" /> : null}
      </button>
      {current && showHome ? (
        <button className="workspace-home-trigger" type="button" title={words.home} aria-label={words.home}
          aria-haspopup="dialog" onClick={() => { setOpen(false); showHome(current.id); }}>
          <WorkspaceGlyph className="global-workspace__chevron" path="M2 7 8 2l6 5v7h-4v-4H6v4H2Z" />
        </button>
      ) : null}
      {open ? (
        <WorkspaceMenu id={menuId} projects={projects} workspaceId={workspaceId} allowGlobal={allowGlobal} menu={menu}
          onChoose={(id) => { if (id !== workspaceId && confirmWorkspaceChange()) setWorkspaceId(id); close(); }} />
      ) : null}
    </div>
  );
}
