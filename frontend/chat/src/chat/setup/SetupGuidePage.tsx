import { useEffect, useState } from "react";

import { text, useLocale } from "../../i18n/index";
import { LoadingState } from "../../layout/LoadingState";
import { PageHeader } from "../../layout/PageHeader";
import type { ProjectOption } from "../../chatOptionTypes";
import { workspaceHref } from "../../features/extensions/workspaceHomeContext";
import { useActiveWorkspace } from "../../features/workspace/useActiveWorkspace";
import { loadSetupStatus } from "./setupGuideApi";
import {
  applySkips,
  readSkips,
  setupSummary,
  unknownSteps,
  writeSkips,
  type SetupStatus,
  type SetupStep,
} from "./setupGuideModel";
import { SetupStepItem } from "./SetupStepItem";
import "./setup-guide.css";

function browserStore(): Storage | null {
  try {
    return window.localStorage;
  } catch {
    return null;
  }
}

// The Setup guide: the platform steps and the steps of the Workspace chosen in the global switch, each
// with one sentence of benefit and one button into the page where it is done. Members see the steps without status.
export function SetupGuidePage({ projects, fallbackWorkspaceId, userId, isAdmin }: {
  projects: ProjectOption[];
  fallbackWorkspaceId?: string | null;
  userId?: string | null;
  isAdmin: boolean;
}) {
  const [workspaceId] = useActiveWorkspace(projects, fallbackWorkspaceId);
  const workspace = projects.find((project) => project.id === workspaceId);
  return <SetupSteps key={JSON.stringify([userId, workspaceId, isAdmin])} userId={userId} isAdmin={isAdmin}
    workspaceId={workspaceId || ""} defaultName={workspace?.name ?? ""} />;
}

function useSetupStatus(workspaceId: string, isAdmin: boolean) {
  const [attempt, retry] = useState(0);
  const [status, setStatus] = useState<SetupStatus | null>(null);
  const [loading, setLoading] = useState(isAdmin);
  const [failed, setFailed] = useState(false);

  useEffect(() => {
    if (!isAdmin) return;
    let current = true;
    setLoading(true);
    setFailed(false);
    loadSetupStatus(workspaceId || null)
      .then((answer) => { if (current) { setStatus(answer); setFailed(!answer); } })
      .catch(() => { if (current) setFailed(true); })
      .finally(() => { if (current) setLoading(false); });
    return () => { current = false; };
  }, [isAdmin, workspaceId, attempt]);

  return { status, loading, failed, load: () => retry((value) => value + 1) };
}

function groupSteps(steps: SetupStep[]) {
  // One bright button: the next step to do (one primary action per page).
  const pendingSetup = steps.some(s => (s.key === "workspace" || s.key === "models") && s.status !== "done");
  const required = steps.filter(step => !step.recommended).map(step =>
    pendingSetup && (step.target === "workspaceModels" || step.target === "chatDevice")
      ? { ...step, status: "open" as const, reason: "", target: null } : step);
  const optional = steps.filter(step => step.recommended);
  const nextKey = required.find(step => step.status !== "done")?.key;
  return { required, optional, nextKey };
}

function useSkippedSteps(userId?: string | null) {
  const [skipped, setSkipped] = useState(() => readSkips(browserStore(), userId));
  const toggleSkip = (key: string) => {
    const next = new Set(skipped);
    if (next.has(key)) next.delete(key);
    else next.add(key);
    setSkipped(next);
    writeSkips(browserStore(), userId, next);
  };
  return { skipped, toggleSkip };
}

function SetupSteps({ workspaceId, defaultName, userId, isAdmin }: {
  workspaceId: string; defaultName: string; userId?: string | null; isAdmin: boolean;
}) {
  const locale = useLocale();
  const { status, loading, failed, load } = useSetupStatus(workspaceId, isAdmin);
  const { skipped, toggleSkip } = useSkippedSteps(userId);

  const steps = applySkips(status?.steps ?? unknownSteps(), skipped);
  const summary = setupSummary(steps);
  const { required, optional, nextKey } = groupSteps(steps);
  const ready = isAdmin && !failed && !loading && status?.workspace?.id === workspaceId && !nextKey;
  const workspaceName = status?.workspace?.name ?? defaultName;

  function renderSteps(group: typeof steps) {
    return <ol className="setup-guide__steps">
      {group.map((step, index) => (
        <SetupStepItem key={step.key} step={step} position={index + 1} isNext={step.key === nextKey} isAdmin={isAdmin}
          workspaceId={workspaceId} workspaceName={workspaceName} onToggleSkip={toggleSkip} />
      ))}
    </ol>;
  }

  return (
    <main className="setup-guide" data-testid="setup-guide">
      <PageHeader eyebrow={text(locale, "Help", "Hilfe")} title={text(locale, "Setup guide", "Einrichtung")}
        purpose={workspaceName || text(locale, "Select a team workspace.", "Wähle einen Team-Arbeitsbereich.")}
        primary={ready ? <a className="admin-panel__action-btn admin-panel__action-btn--primary"
          href={workspaceHref(workspaceId, { area: "chat" })}>{text(locale, "Start a chat", "Chat starten")}</a> : null}
        secondary={isAdmin && status ? <span className="setup-guide__count">{text(locale, `${summary.done} of ${summary.total} done`, `${summary.done} von ${summary.total} erledigt`)}</span> : null} />
      <div className="setup-guide__body">
        {loading && !status ? <LoadingState label={text(locale, "the setup status", "Einrichtungsstatus")} rows={7} onRetry={load} /> : null}
        {failed ? <p className="admin-panel__error" role="alert">
          {text(locale, "The setup status could not be loaded.", "Der Einrichtungsstatus konnte nicht geladen werden.")}{" "}
          <button type="button" className="admin-panel__action-btn" onClick={load}>{text(locale, "Try again", "Erneut versuchen")}</button>
        </p> : null}
        {!isAdmin ? <p className="admin-panel__hint">{text(locale, "An administrator sees which steps are done.", "Administratoren sehen den Fortschritt.")}</p> : null}
        {!loading || status ? (
          <>
            {renderSteps(required)}
            {isAdmin && required.some(step => step.target === "chatDevice") ? (
              <button type="button" className="admin-panel__action-btn" disabled={loading} onClick={load}>
                {text(locale, "Check again", "Erneut prüfen")}
              </button>
            ) : null}
            <details className="setup-guide__optional" open={optional.some(step => step.status === "attention")}>
              <summary>{text(locale, "Connections, knowledge and access", "Verbindungen, Wissen und Zugriff")}</summary>
              {renderSteps(optional)}
            </details>
          </>
        ) : null}
      </div>
    </main>
  );
}
