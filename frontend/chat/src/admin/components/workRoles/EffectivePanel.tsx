import { useEffect, useState } from "react";

import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { SidePanel } from "../../../layout/SidePanel";
import { listConnections } from "../connections/connectionsApi";
import { EffectiveFacts } from "./EffectiveFacts";
import { listFunctions, loadEffective } from "./workRolesApi";
import { errorView, trustedBadge, type ErrorView } from "./workRolesModel";
import { ErrorLine } from "./WorkRolesParts";
import type { EffectivePermission, WorkFunction } from "./workRolesTypes";

// The member's effective permission, and the functions and connections that name what it refers to.
function useEffectivePermission(workspaceId: string, memberId: string) {
  const [effective, setEffective] = useState<EffectivePermission | null>(null);
  const [functions, setFunctions] = useState<WorkFunction[]>([]);
  const [connections, setConnections] = useState<Array<{ id: string; name: string }>>([]);
  const [error, setError] = useState<ErrorView | null>(null);

  useEffect(() => {
    let cancelled = false;
    setEffective(null);
    loadEffective(workspaceId, memberId)
      .then((answer) => { if (!cancelled) setEffective(answer); })
      .catch((failure) => {
        const spoken = getLocale();
        if (!cancelled) setError(errorView(failure, t(spoken, "The member's permission could not be loaded.", "Die Berechtigung des Mitglieds konnte nicht geladen werden."), spoken));
      });
    listFunctions(workspaceId).then((list) => { if (!cancelled) setFunctions(list); }).catch(() => undefined);
    void listConnections().then((result) => {
      if (!cancelled && result.kind === "ok") setConnections(result.connections.map((c) => ({ id: c.id, name: c.name })));
    });
    return () => { cancelled = true; };
  }, [workspaceId, memberId]);

  return { effective, functions, connections, error };
}

// What one member gets in a Workspace (contract §2 EffectivePermission): their roles and how each reaches them,
// the functions in words, the connections they may write through, and whether chat writes skip confirmation.
export function EffectivePanel({ workspaceId, workspaceName, member, onClose }: {
  workspaceId: string;
  workspaceName: string;
  member: { id: string; label: string };
  onClose: () => void;
}) {
  const { effective, functions, connections, error } = useEffectivePermission(workspaceId, member.id);
  const locale = useLocale();
  return (
    <SidePanel title={member.label} subtitle={t(locale, `What they get in ${workspaceName}`, `Was das Mitglied in ${workspaceName} erhält`)} onClose={onClose} testId="effective-panel"
      footer={<button type="button" className="ds-btn" onClick={onClose}>{t(locale, "Close", "Schließen")}</button>}>
      <ErrorLine error={error} />
      {!effective && !error ? <p className="wr-hint" role="status">{t(locale, "Loading…", "Wird geladen…")}</p> : null}
      {effective ? (
        <div className="wr-form">
          {effective.platform_admin ? <p className="wr-notice wr-notice--neutral">{t(locale, "Platform admin: never limited by roles.", "Plattform-Admin: nie durch Rollen eingeschränkt.")}</p> : null}
          {!effective.enforced && !effective.platform_admin ? (
            <p className="wr-notice wr-notice--neutral">{t(locale, "Role-based tools is off in this Workspace, so this applies once it is turned on.",
              "Rollenbasierte Werkzeuge sind in diesem Arbeitsbereich ausgeschaltet; dies gilt, sobald sie eingeschaltet werden.")}</p>
          ) : null}
          {effective.trusted ? <p className="wr-notice" data-testid="effective-trusted">{trustedBadge(locale)}: {t(locale, "their chat writes run without confirming a write plan first.",
            "Schreibvorgänge aus dem Chat laufen ohne vorherige Bestätigung eines Schreibplans.")}</p> : null}
          {effective.empty_reason ? <p className="wr-notice">{effective.empty_reason}</p> : null}
          <EffectiveFacts effective={effective} functions={functions} connections={connections} />
        </div>
      ) : null}
    </SidePanel>
  );
}
