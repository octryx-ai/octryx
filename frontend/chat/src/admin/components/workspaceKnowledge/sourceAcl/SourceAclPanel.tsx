import { useState } from "react";
import { SidePanel } from "../../../../layout/SidePanel";
import { StatusLabel } from "../../../../layout/StatusLabel";
import { FormSection } from "../../../../layout/FormSection";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { sourceAclApi } from "./sourceAclApi";
import {
  sourceAclPanelView, sourceAclPreviewOf, sourceAclPreviewText, sourceAclRefusal, sourceAclSummary, sourceAclTitle, sourceAclUnreadable,
} from "./sourceAclModel";
import type { SourceAcl, SourceAclPreview } from "./sourceAclModel";

// The "Change" panel of the source permissions: the state now, the required reason, a preview (dry run) and the
// change itself, which the section confirms.
export function SourceAclPanel({ workspaceId, acl, onClose, onConfirm }: {
  workspaceId: string;
  acl: SourceAcl;
  onClose: () => void;
  onConfirm: (target: boolean, reason: string, previewText: string) => void;
}) {
  const locale = useLocale();
  const [reason, setReason] = useState("");
  const [preview, setPreview] = useState<SourceAclPreview | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<{ text: (locale: Locale) => string } | null>(null);
  const view = sourceAclPanelView({ acl, reason, preview, busy, locale });

  async function runPreview() {
    setBusy(true);
    setError(null);
    try {
      const answer = sourceAclPreviewOf(await sourceAclApi.put(workspaceId, view.target, reason, true));
      setPreview(answer);
      if (!answer) setError({ text: sourceAclUnreadable });
    } catch (failure) {
      setPreview(null);
      setError({ text: (shown) => sourceAclRefusal(failure, shown) });
    } finally {
      setBusy(false);
    }
  }

  return (
    <SidePanel title={text(locale, "Source permissions", "Quellberechtigungen")} onClose={onClose} testId="source-acl-panel" size="narrow"
      footer={<>
        <button type="button" className="admin-panel__action-btn" onClick={onClose}>{text(locale, "Cancel", "Abbrechen")}</button>
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" disabled={!view.confirmEnabled}
          title={view.waiting ?? undefined} data-testid="source-acl-confirm"
          onClick={() => preview && onConfirm(view.target, reason, sourceAclPreviewText(preview, locale))}>{view.actionLabel}</button>
      </>}>
      <SourceAclNow acl={acl} />
      <SourceAclChangeForm view={view} reason={reason} busy={busy} error={error?.text(locale) ?? null} onPreview={() => void runPreview()}
        onReason={(next) => { setReason(next); setError(null); }} />
    </SidePanel>
  );
}

function SourceAclNow({ acl }: { acl: SourceAcl }) {
  const locale = useLocale();
  const summary = sourceAclSummary(acl, locale);
  return (
    <FormSection title={sourceAclTitle(locale)}>
      <div className="source-acl__title"><span>{text(locale, "Now", "Aktuell")}</span><StatusLabel label={summary.label} tone="neutral" /></div>
      <p className="source-acl__text">{summary.heldBack}</p>
      {summary.note ? <p className="source-acl__text admin-panel__muted">{summary.note}</p> : null}
      <p className="source-acl__text admin-panel__muted">
        {text(locale, "On, items restricted by grant are indexed and found only by the members their source admits. Off, they are held "
          + "back, and a restricted source syncs nothing people can find.",
        "Eingeschaltet werden eingeschränkte Einträge indexiert und nur von den Mitgliedern gefunden, die ihre Quelle zulässt. "
          + "Ausgeschaltet werden sie zurückgehalten, und eine eingeschränkte Quelle synchronisiert nichts Auffindbares.")}
      </p>
    </FormSection>
  );
}

function SourceAclChangeForm({ view, reason, busy, error, onReason, onPreview }: {
  view: ReturnType<typeof sourceAclPanelView>;
  reason: string;
  busy: boolean;
  error: string | null;
  onReason: (reason: string) => void;
  onPreview: () => void;
}) {
  const locale = useLocale();
  return (
    <FormSection title={text(locale, `${view.actionLabel} for this Workspace`, `Für diesen Workspace ${view.target ? "einschalten" : "ausschalten"}`)}>
      <label className="admin-panel__field">
        <span>{text(locale, "Reason (required)", "Begründung (Pflichtfeld)")}</span>
        <textarea className="admin-panel__input" rows={3} value={reason} data-testid="source-acl-reason"
          placeholder={text(locale, "Why this Workspace changes it, for the audit log", "Grund der Änderung für das Prüfprotokoll")}
          onChange={(event) => onReason(event.target.value)} />
      </label>
      <div>
        <button type="button" className="admin-panel__action-btn" disabled={!view.previewEnabled}
          onClick={onPreview} data-testid="source-acl-preview">{busy ? text(locale, "Checking…", "Wird geprüft…") : text(locale, "Preview", "Vorschau")}</button>
      </div>
      {view.previewText ? (
        <p className="source-acl__preview" role="status" data-testid="source-acl-preview-result">{view.previewText}</p>
      ) : null}
      {error ? <p className="admin-panel__error" role="alert">{error}</p> : null}
      {view.waiting ? <p className="admin-panel__muted source-acl__text">{view.waiting}</p> : null}
    </FormSection>
  );
}
