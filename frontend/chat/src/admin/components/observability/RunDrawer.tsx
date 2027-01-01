import { useOpsText } from "./opsText";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { formatTime } from "./obFormat";
import { RunDecisionsAndCost, RunFacts, RunSetupAndContent, RunSteps } from "./RunDrawerParts";
import { sessionLink, type RunRow } from "./runsModel";
import { useRunDetail } from "./useRunDetail";

type Props = {
  runKey: string;
  // The list row when opened from Runs; from elsewhere (a decision) the drawer reads everything from the detail.
  row?: RunRow;
  readJson: ReadJsonFn;
  onClose: () => void;
};

// Run drawer: steps, tool calls, cost and effective setup without content; content is an audited admin read.
export function RunDrawer({ runKey, row, readJson, onClose }: Props) {
  const t = useOpsText();
  const { detail, error, content, showSetup, setShowSetup, showContent } = useRunDetail(readJson, runKey);
  const chatHref = sessionLink(detail);
  const footer = (
    <>
      {chatHref ? (
        <a className="admin-panel__action-btn" href={chatHref}>{t("Open session", "Sitzung öffnen")}</a>
      ) : detail?.session_id ? (
        <span className="ob-muted" title={t("A chat opens only for the user who owns it.", "Nur der Eigentümer kann diesen Chat öffnen.")}>{t("Owner only", "Nur Eigentümer")}</span>
      ) : null}
      <button
        type="button"
        className="admin-panel__action-btn"
        disabled={!detail?.effective_setup}
        aria-expanded={showSetup}
        onClick={() => setShowSetup(!showSetup)}
      >
        {t("Effective setup", "Wirksame Konfiguration")}
      </button>
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t("Close", "Schließen")}</button>
    </>
  );

  return (
    <SettingsDrawer
      eyebrow={`${t("Run", "Lauf")} · ${formatTime(row?.time ?? detail?.ended_at ?? null)} · ${row?.source ?? detail?.source ?? ""}`}
      title={row?.agent_label ?? detail?.agent_label ?? "Chat"}
      size="detail"
      onClose={onClose}
      footer={footer}
    >
      <RunFacts row={row} detail={detail} />
      {error ? <div className="ob-warn" role="alert">{error}</div> : null}
      {!detail && !error ? <span className="ob-muted">{t("Loading the run…", "Lauf wird geladen…")}</span> : null}
      {detail ? (
        <>
          <RunSteps detail={detail} />
          <RunDecisionsAndCost detail={detail} />
          <RunSetupAndContent detail={detail} showSetup={showSetup} content={content} onShowContent={() => void showContent()} />
        </>
      ) : null}
    </SettingsDrawer>
  );
}
