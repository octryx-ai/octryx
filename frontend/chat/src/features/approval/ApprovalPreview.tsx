import { useState } from "react";

import type { ApprovalSummary } from "../../chatDecisionTypes";
import { text, useLocale } from "../../i18n/index";
import { RedactedText } from "../redaction/RedactedText";
import { RestRequestPreview } from "./RestRequestPreview";
import { restRequestView } from "./restRequestView";

// The change an approval asks for, as the server stored it (masked since): a REST request in its own layout,
// otherwise the generic preview (title, summary, command, before and after, details lines). The chat's approval card
// and the approval detail page share it; only the chat offers "Retry from preview". The approval's title is the card's or
// page's own (the server's words), so the preview does not repeat it.
export function ApprovalPreview({
  preview,
  onRetryFromPreview,
  retryPrompt,
  actionsDisabled = false,
  details: servedDetails = null,
}: {
  preview: ApprovalSummary["changePreview"];
  // The server's readable detail lines (`approval/presentation.approval_texts`), served with every approval.
  details?: string[] | null;
  onRetryFromPreview?: (previewId: string, prompt: string) => Promise<void>;
  retryPrompt?: string | null;
  actionsDisabled?: boolean;
}) {
  const locale = useLocale();
  const [retrying, setRetrying] = useState(false);
  const payload = preview?.preview;
  if (!payload || typeof payload !== "object") {
    return null;
  }
  const previewId = String(preview?.id || "").trim();
  const record = payload as Record<string, unknown>;
  // A custom REST write (backend): the request it would send, readable, masked by the server.
  const restView = restRequestView(record, locale);
  if (restView) return <RestRequestPreview view={restView} />;
  const summary = textField(record, "summary");
  const details = (servedDetails ?? []).filter(Boolean);
  const disabled = actionsDisabled || retrying;

  async function triggerRetryFromPreview() {
    if (!previewId || !onRetryFromPreview || !retryPrompt || disabled) return;
    setRetrying(true);
    try {
      await onRetryFromPreview(previewId, retryPrompt);
    } finally {
      setRetrying(false);
    }
  }

  return (
    <section className="approval-preview">
      {summary ? (
        <div className="approval-preview__header">
          <div className="approval-preview__summary"><RedactedText value={summary} /></div>
        </div>
      ) : null}
      {previewId && retryPrompt && onRetryFromPreview ? (
        <RetryAction disabled={disabled} retrying={retrying} onRetry={() => void triggerRetryFromPreview()} />
      ) : null}
      <PreviewChange record={record} />
      {details.length ? (
        <ul className="approval-preview__list">
          {details.map((item, index) => (
            <li key={`${item}-${index}`}><RedactedText value={item} /></li>
          ))}
        </ul>
      ) : null}
    </section>
  );
}

function RetryAction({ disabled, retrying, onRetry }: { disabled: boolean; retrying: boolean; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <div className="approval-preview__actions">
      <button
        type="button"
        className="plain-button approval-card__button approval-card__button--retry"
        disabled={disabled}
        onClick={onRetry}
      >
        {retrying ? text(locale, "Rerunning…", "Wird erneut ausgeführt…") : text(locale, "Retry from preview", "Ab Vorschau wiederholen")}
      </button>
    </div>
  );
}

function textField(record: Record<string, unknown>, key: string): string {
  const value = record[key];
  return typeof value === "string" ? value : "";
}

function jsonField(record: Record<string, unknown>, key: string): string {
  const value = record[key];
  return value && typeof value === "object" ? JSON.stringify(value, null, 2) : "";
}

function PreviewChange({ record }: { record: Record<string, unknown> }) {
  const locale = useLocale();
  const command = textField(record, "command");
  const cwd = textField(record, "cwd");
  const path = textField(record, "path");
  const before = jsonField(record, "before");
  const after = jsonField(record, "after");
  return (
    <>
      {command ? <pre className="approval-preview__code"><RedactedText value={command} /></pre> : null}
      {cwd || path ? (
        <div className="approval-preview__meta">
          {cwd ? <span>{text(locale, "cwd", "Arbeitsverzeichnis")}: {cwd}</span> : null}
          {path ? <span>{text(locale, "path", "Pfad")}: {path}</span> : null}
        </div>
      ) : null}
      {before ? (
        <details className="approval-preview__details">
          <summary>{text(locale, "Before", "Vorher")}</summary>
          <pre className="approval-preview__code"><RedactedText value={before} /></pre>
        </details>
      ) : null}
      {after ? (
        <details className="approval-preview__details" open>
          <summary>{text(locale, "Planned change", "Geplante Änderung")}</summary>
          <pre className="approval-preview__code"><RedactedText value={after} /></pre>
        </details>
      ) : null}
    </>
  );
}
