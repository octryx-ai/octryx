import { useCallback, useEffect, useMemo, useRef, useState, type RefObject } from "react";

import "./approvalDetail.css";
import { text, useLocale, type Locale } from "../../i18n/index";
import { AdminDetailFacts } from "../navigation/AdminDetailFacts";
import { StatusLabel } from "../../layout/StatusLabel";
import { approvalDecisionErrorText, type ApprovalDecisionKind } from "./approvalCardActions";
import { responseDetailCode, responseDetailText } from "../api/chatApiClient";
import { RedactedText } from "../redaction/RedactedText";
import { ApprovalPreview } from "./ApprovalPreview";
import { approvalTime } from "./approvalTime";
import { ConnectorWriteFields } from "./ConnectorWriteCard";
import { RestRequestPreview } from "./RestRequestPreview";
import { WriteList, WritePlanScope } from "./WritePlanCard";
import {
  approvalDecisionRequest,
  approvalDetailActions,
  approvalDetailLinks,
  approvalDetailNote,
  approvalDetailState,
  approvalDetailStatus,
  approvalIdFromSearch,
  approvalTexts,
  approvalPreviewKind,
  personText,
  type ApprovalAnswer,
  type ApprovalDetail,
  type ApprovalDetailState,
} from "./approvalDetailModel";
import { connectorWriteView } from "./connectorWriteView";
import { restRequestView } from "./restRequestView";
import { writePlanView } from "./writePlanView";

type Project = { id: string; name: string };
type Refusal = { decision: ApprovalDecisionKind; status: number | null; message: string; code: string | null };

async function fetchJson(url: string, init?: RequestInit): Promise<{ status: number; payload: unknown }> {
  try {
    const response = await fetch(url, {
      credentials: "same-origin",
      headers: { Accept: "application/json", ...(init?.body ? { "Content-Type": "application/json" } : {}) },
      ...init,
    });
    return { status: response.status, payload: await response.json().catch(() => null) };
  } catch {
    return { status: 0, payload: null };
  }
}

const isReady = (answer: ApprovalAnswer | null) => approvalDetailState(answer).kind === "ready";

function pageState(approvalId: string | null, answer: ApprovalAnswer | null, locale: Locale): ApprovalDetailState {
  if (approvalId) return approvalDetailState(answer, locale);
  return { kind: "message", text: text(locale, "No approval is named in the address.", "In der Adresse ist keine Freigabe angegeben.") };
}

// Operations › Decisions › Approval: one approval as the server stored it (backend). Status, who asked and who
// decided, the Workspace and the chat or run it belongs to, the masked preview, and while it waits the decisions the
// server offers. Out of reach or unknown is one sentence.
export function ApprovalDetailPage({ projects }: { projects: Project[] }) {
  const [approvalId] = useState(() => approvalIdFromSearch(typeof window === "undefined" ? "" : window.location.search));
  const locale = useLocale();
  // The answer and the refusal are kept as received and worded on render, so a language change never loads again.
  const [answer, setAnswer] = useState<ApprovalAnswer | null>(null);
  const [busy, setBusy] = useState(false);
  const [refusal, setRefusal] = useState<Refusal | null>(null);
  const [recorded, setRecorded] = useState(false);
  const state = useMemo(() => pageState(approvalId, answer, locale), [approvalId, answer, locale]);

  // A refresh that fails keeps the approval on screen; only the first load may answer with a message.
  const load = useCallback(async () => {
    if (!approvalId) return;
    const next = await fetchJson(`/api/v1/approvals/${encodeURIComponent(approvalId)}`);
    setAnswer((current) => (!isReady(next) && isReady(current) ? current : next));
  }, [approvalId]);

  useEffect(() => {
    void load();
  }, [load]);

  const refresh = async () => {
    setBusy(true);
    await load();
    setBusy(false);
  };

  if (state.kind === "loading") return <p className="ob-muted" data-testid="approval-detail-loading">{text(locale, "Loading the approval…", "Freigabe wird geladen…")}</p>;
  if (state.kind === "message") return <ApprovalMessage state={state} busy={busy} onRetry={() => void refresh()} />;

  const decide = async (detail: ApprovalDetail, decision: ApprovalDecisionKind) => {
    setBusy(true);
    setRefusal(null);
    const request = approvalDecisionRequest(detail, decision);
    const result = await fetchJson(request.url, { method: "POST", ...(request.body ? { body: request.body } : {}) });
    if (result.status < 200 || result.status >= 300) {
      const reason = (result.payload as { detail?: unknown } | null)?.detail;
      setRefusal({ decision, status: result.status || null, message: responseDetailText(reason), code: responseDetailCode(reason) });
    } else setRecorded(true);
    await load();
    setBusy(false);
  };
  const error = refusal ? approvalDecisionErrorText(refusal.decision, refusal.status, refusal.message, refusal.code, locale) : null;

  return <ApprovalDetailView detail={state.detail} projects={projects} busy={busy} error={error} recorded={recorded}
    onDecide={decide} onRefresh={() => void refresh()} />;
}

// Why nothing is shown, a retry where one can help, and the way back.
function ApprovalMessage({ state, busy, onRetry }: {
  state: Extract<ApprovalDetailState, { kind: "message" }>; busy: boolean; onRetry: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="approval-detail">
      <p className="approval-detail__message" role="status" data-testid="approval-detail-message">{state.text}</p>
      <div className="approval-detail__actions">
        {state.retry ? <button type="button" className="ds-btn ds-btn--primary" disabled={busy} onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button> : null}
        {window.history?.length > 1
          ? <button type="button" className="ds-btn" onClick={() => window.history.back()}>{text(locale, "Go back", "Zurück")}</button>
          : <a className="ds-btn" href="/chat">{text(locale, "Open the chats", "Chats öffnen")}</a>}
      </div>
    </div>
  );
}

// After a decision its button is gone, so the focus moves to the title above the new status.
function useFocusWhen(done: boolean) {
  const target = useRef<HTMLHeadingElement | null>(null);
  useEffect(() => {
    if (done) target.current?.focus();
  }, [done]);
  return target;
}

export function ApprovalDetailView({ detail, projects, busy, error, recorded = false, onDecide, onRefresh }: {
  detail: ApprovalDetail;
  projects: Project[];
  busy: boolean;
  error: string | null;
  recorded?: boolean;
  onDecide: (detail: ApprovalDetail, decision: ApprovalDecisionKind) => void;
  onRefresh?: () => void;
}) {
  const locale = useLocale();
  const asked = text(locale, "What was asked", "Was angefragt wurde");
  const heading = useFocusWhen(recorded);
  const kind = approvalPreviewKind(detail.payload);
  return (
    <article className="approval-detail" data-testid="approval-detail" data-status={detail.status}>
      <ApprovalDetailHead detail={detail} heading={heading} />
      <div role="status" className="approval-detail__recorded">
        {recorded ? (
          <>
            <span>{text(locale, "Your decision was recorded.", "Deine Entscheidung wurde gespeichert.")}{detail.status === "pending"
              ? text(locale, " This page still shows the approval as waiting.", " Diese Seite zeigt die Freigabe noch als wartend.") : ""}</span>
            {detail.status === "pending" && onRefresh ? (
              <button type="button" className="ds-link-button" disabled={busy} onClick={onRefresh}>{text(locale, "Check again", "Erneut prüfen")}</button>
            ) : null}
          </>
        ) : null}
      </div>
      <section className="approval-detail__section" aria-label={asked}>
        <h3 className="approval-detail__section-title">{asked}</h3>
        <ApprovalDetailPreview detail={detail} kind={kind} />
      </section>
      <ApprovalFacts detail={detail} projects={projects} />
      {error ? <p className="approval-detail__error" role="alert" data-testid="approval-detail-error">{error}</p> : null}
      {recorded ? null : <ApprovalDecide detail={detail} kind={kind} busy={busy} onDecide={onDecide} />}
    </article>
  );
}

function ApprovalDetailHead({ detail, heading }: { detail: ApprovalDetail; heading: RefObject<HTMLHeadingElement> }) {
  const locale = useLocale();
  const status = approvalDetailStatus(detail.status, locale);
  const texts = approvalTexts(detail, detail.payload, locale);
  return (
    <header className="approval-detail__head">
      <div className="approval-detail__heading">
        <h2 className="approval-detail__title" ref={heading} tabIndex={-1}><RedactedText value={texts.title} /></h2>
        {texts.subtitle ? (
          <p className="approval-detail__subtitle" data-testid="approval-detail-subtitle"><RedactedText value={texts.subtitle} /></p>
        ) : null}
      </div>
      <StatusLabel label={status.label} tone={status.tone} testId="approval-detail-status" />
    </header>
  );
}

const timeSuffix = (value: string | null, locale: Locale) => (value ? ` · ${approvalTime(value, locale)}` : "");

function decidedText(detail: ApprovalDetail, locale: Locale): string {
  const { label } = approvalDetailStatus(detail.status, locale);
  const resolved = timeSuffix(detail.resolvedAt, locale);
  if (detail.status !== "pending" && (detail.approvedBy || detail.approvedByName)) {
    return `${label} ${text(locale, "by", "von")} ${personText(detail.approvedByName, detail.approvedBy, locale)}${resolved}`;
  }
  return detail.status === "expired" && resolved ? `${label}${resolved}` : "";
}

function ApprovalFacts({ detail, projects }: { detail: ApprovalDetail; projects: Project[] }) {
  const locale = useLocale();
  const workspace = detail.workspaceId ? projects.find((project) => project.id === detail.workspaceId)?.name ?? detail.workspaceId : "";
  return (
    <AdminDetailFacts testId="approval-detail-facts" facts={[
      { label: text(locale, "Requested", "Angefragt"),
        value: `${personText(detail.requestedByName, detail.requestedBy, locale)}${timeSuffix(detail.createdAt, locale)}` },
      { label: text(locale, "Decided", "Entschieden"), value: decidedText(detail, locale) },
      { label: text(locale, "Note", "Notiz"), value: detail.decisionNote ? <RedactedText value={detail.decisionNote} /> : "" },
      { label: text(locale, "Workspace", "Arbeitsbereich"), value: workspace },
      ...approvalDetailLinks(detail, locale).map((link) => ({
        label: link.label, value: <a className="ds-link-button" href={link.href} data-testid="approval-detail-link">{link.text}</a>,
      })),
      { label: text(locale, "Approval", "Freigabe"), value: <span className="approval-detail__id" title={detail.id}>{detail.id}</span> },
    ]} />
  );
}

function ApprovalDecide({ detail, kind, busy, onDecide }: {
  detail: ApprovalDetail;
  kind: ReturnType<typeof approvalPreviewKind>;
  busy: boolean;
  onDecide: (detail: ApprovalDetail, decision: ApprovalDecisionKind) => void;
}) {
  const locale = useLocale();
  const actions = approvalDetailActions(detail, kind, locale);
  if (!actions.length) {
    return detail.status === "pending" ? (
      <p className="approval-detail__note">
        {detail.kind === "governance"
          ? text(locale, "This publication is decided on its publishing page.", "Über diese Veröffentlichung wird auf ihrer Veröffentlichungsseite entschieden.")
          : text(locale, "No decision is offered to you for this approval.", "Für diese Freigabe steht dir keine Entscheidung zur Verfügung.")}
      </p>
    ) : null;
  }
  return (
    <section className="approval-detail__decide" aria-label={text(locale, "Decide", "Entscheiden")} data-testid="approval-detail-decide">
      <span className="approval-detail__note">{approvalDetailNote(actions, kind, locale)}</span>
      <div className="approval-detail__actions">
        {actions.map((action) => (
          <button key={action.kind} type="button" disabled={busy} data-testid={`approval-detail-${action.kind}`}
            className={action.kind === "approve" ? "ds-btn ds-btn--primary" : "ds-btn"}
            onClick={() => onDecide(detail, action.kind)}>
            {action.label}
          </button>
        ))}
      </div>
    </section>
  );
}

function ApprovalDetailPreview({ detail, kind }: { detail: ApprovalDetail; kind: ReturnType<typeof approvalPreviewKind> }) {
  const locale = useLocale();
  const payload = detail.payload;
  if (kind === "plan") {
    const plan = writePlanView(payload, locale);
    return plan ? (
      <div className="write-plan approval-detail__plan">
        {plan.request ? <p className="write-plan__request"><RedactedText value={plan.request} /></p> : null}
        <WritePlanScope groups={plan.scope} />
        <WriteList writes={plan.writes} startOpen={!plan.many} />
      </div>
    ) : null;
  }
  if (kind === "rest") {
    const view = restRequestView(payload, locale);
    return view ? <RestRequestPreview view={view} /> : null;
  }
  if (kind === "connector") {
    const view = connectorWriteView(payload, typeof payload?.toolName === "string" ? payload.toolName : null);
    return view ? <ConnectorWriteFields view={view} /> : null;
  }
  if (kind === "generic") return <ApprovalPreview preview={{ id: "", preview: payload }} details={detail.details} />;
  return (
    <p className="ob-muted">
      {detail.action ? <RedactedText value={detail.action} />
        : text(locale, "No preview was stored for this approval.", "Für diese Freigabe wurde keine Vorschau gespeichert.")}
    </p>
  );
}
