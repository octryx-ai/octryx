import { useOpsText, currentText } from "./opsText";
import { useEffect, useState } from "react";

import { approvalDetailHref } from "../../../features/approval/approvalDetailModel";
import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import type { ReadJsonFn } from "../../hooks/useAdminTabLoader.types";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { Badge } from "./obUi";
import { formatTime, readErrorMessage } from "./obFormat";
import {
  decisionOutcomeLabel,
  decisionTone,
  EDIT_TARGETS,
  gateLabel,
  type DecisionDetail,
} from "./decisionsModel";

type Props = { decisionId: string; readJson: ReadJsonFn; onClose: () => void; onOpenRun: (runKey: string) => void };

// Decision drawer: outcome, gate, who and where, why (the reason given at the time is kept), the approval
// lifecycle, and links to the run and to the screen where the deciding rule is edited. Nothing is decided here.
export function DecisionDrawer({ decisionId, readJson, onClose, onOpenRun }: Props) {
  const t = useOpsText();
  const { openAdminTab } = useAdminNavigation();
  const [detail, setDetail] = useState<DecisionDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let active = true;
    readJson<DecisionDetail>(`/api/v1/observability/decisions/${encodeURIComponent(decisionId)}`)
      .then((payload) => active && setDetail(payload))
      .catch((loadError) => active && setError(readErrorMessage(loadError, currentText("The decision could not be loaded.", "Die Entscheidung konnte nicht geladen werden."))));
    return () => {
      active = false;
    };
  }, [decisionId, readJson]);

  const target = detail ? EDIT_TARGETS[detail.gate] : undefined;
  const editRule = () => {
    if (!target) return;
    if (target.tab) openAdminTab(target.tab);
    else if (target.href) window.location.assign(target.href);
  };
  const footer = <DecisionFooter detail={detail} target={target} onOpenRun={onOpenRun} editRule={editRule} />;

  return (
    <SettingsDrawer
      eyebrow={detail ? `${t("Decision", "Entscheidung")} · ${formatTime(detail.time)} · ${gateLabel(detail.gate)}` : t("Decision", "Entscheidung")}
      title={detail?.what || t("Decision", "Entscheidung")}
      size="detail"
      onClose={onClose}
      footer={footer}
    >
      {error ? <div className="ob-warn" role="alert">{error}</div> : null}
      {!detail && !error ? <span className="ob-muted">{t("Loading the decision…", "Entscheidung wird geladen…")}</span> : null}
      {detail ? <DecisionBody detail={detail} target={target} /> : null}
    </SettingsDrawer>
  );
}

type EditTarget = (typeof EDIT_TARGETS)[string];

// Open approval, Open run (when the run still exists) and the link to where the deciding rule is edited.
function DecisionFooter({ detail, target, onOpenRun, editRule }: {
  detail: DecisionDetail | null; target: EditTarget | undefined; onOpenRun: (runKey: string) => void; editRule: () => void;
}) {
  const t = useOpsText();
  return (
    <>
      {detail?.approval_id ? (
        <a className="admin-panel__action-btn" href={approvalDetailHref(detail.approval_id)} data-testid="decision-open-approval">
          {t("Open approval", "Freigabe öffnen")}
        </a>
      ) : null}
      <button type="button" className="admin-panel__action-btn" disabled={!detail?.run_exists}
        onClick={() => detail?.run_key && onOpenRun(detail.run_key)}>
        {t("Open run", "Lauf öffnen")}
      </button>
      {target ? (
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" onClick={editRule}>
          {t("Edit rule in", "Regel bearbeiten in")} {target.label.split(" → ")[0]}
        </button>
      ) : null}
    </>
  );
}

// Outcome, gate, who and where, why, the approval lifecycle and the request's counts.
function DecisionBody({ detail, target }: { detail: DecisionDetail; target: EditTarget | undefined }) {
  const t = useOpsText();
  return (
    <>
      <div className="ob-kv">
        <div><b>{t("Outcome", "Ergebnis")}</b><Badge tone={decisionTone(detail.outcome)}>{decisionOutcomeLabel(detail.outcome)}</Badge></div>
        <div><b>{t("Gate", "Prüfstelle")}</b>{gateLabel(detail.gate)}</div>
        <div><b>{t("Who · where", "Wer · wo")}</b>{detail.decided_by ?? detail.who} · {detail.workspace_name ?? t("global", "plattformweit")}</div>
        <div><b>{t("Engine mode", "Engine-Modus")}</b>{detail.mode}</div>
      </div>
      <section className="work-detail__section">
        <h3>{t("Why", "Begründung")}</h3>
        {detail.subtitle ? <div>{detail.subtitle}</div> : null}
        <div>{detail.rule ?? t("No rule recorded", "Keine Regel erfasst")}</div>
        {detail.rule_code ? <span className="ob-muted"><code>{detail.rule_code}</code></span> : null}
        {detail.reason ? <div>{detail.reason}</div> : null}
        <span className="ob-muted">{t("The reason given at the time is kept; a later decision adds a record, it never overwrites this one.", "Die ursprüngliche Begründung bleibt erhalten. Eine spätere Entscheidung legt einen neuen Eintrag an.")}</span>
        {target ? <span className="ob-muted">{t("Rules are edited in", "Regeln bearbeiten in")} {target.label}.</span> : null}
      </section>
      {detail.lifecycle.length > 1 ? (
        <section className="work-detail__section">
          <h3>{t("Approval lifecycle", "Freigabeverlauf")}</h3>
          <div className="ob-steps">
            {detail.lifecycle.map((item) => (
              <div className="ob-step" key={item.id}>
                <span className="ob-mono">{formatTime(item.time)}</span>
                <span>{item.decided_by ? `${t("by", "von")} ${item.decided_by}` : `${t("requested by", "angefragt von")} ${item.who}`}{item.reason ? ` · ${item.reason}` : ""}</span>
                <Badge tone={decisionTone(item.outcome)}>{decisionOutcomeLabel(item.outcome)}</Badge>
              </div>
            ))}
          </div>
        </section>
      ) : null}
      {detail.content || detail.obligation ? (
        <section className="work-detail__section">
          <h3>{t("Request (counts only)", "Anfrage (nur Anzahl)")}</h3>
          <pre className="ob-diff">{JSON.stringify({ content: detail.content, obligation: detail.obligation }, null, 2)}</pre>
        </section>
      ) : null}
    </>
  );
}
