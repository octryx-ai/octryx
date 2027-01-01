import { useCallback, useEffect, useState } from "react";
import { StatusLabel } from "../../../../layout/StatusLabel";
import { useConfirmAction } from "../../../../features/confirm/useConfirmAction";
import { requestedSourceAcl } from "../../../../features/workspaceKnowledge/sourceLinks";
import { text, useLocale } from "../../../../i18n/index";
import type { Locale } from "../../../../i18n/index";
import { sourceAclApi } from "./sourceAclApi";
import {
  sourceAclAction, sourceAclDoneText, sourceAclOf, sourceAclRefusal, sourceAclSummary, sourceAclTitle,
} from "./sourceAclModel";
import type { SourceAcl } from "./sourceAclModel";
import { SourceAclPanel } from "./SourceAclPanel";
import "./source-acl.css";

// Knowledge › Sources, below the list (platform admins only): whether this Workspace enforces source
// permissions and how many restricted items are held back. "Change" opens a panel with the required reason, a preview
// (dry run) of the change, and the change itself after an in-page confirmation. A link with ?source_acl=open (the
// held-back notice of a REST source) opens the panel directly.

const opened = () => {
  try { return requestedSourceAcl(typeof window === "undefined" ? "" : window.location?.search ?? ""); } catch { return false; }
};

// Kept as a function of the language, so an open page follows a language change.
type Problem = { text: (locale: Locale) => string };
const UNREADABLE: Problem = { text: (locale) => text(locale, "The server's answer could not be read. Reload the page.",
  "Die Antwort des Servers konnte nicht gelesen werden. Laden Sie die Seite neu.") };

export function SourceAclSection({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const [acl, setAcl] = useState<SourceAcl | null>(null);
  const [problem, setProblem] = useState<Problem | null>(null);
  const [open, setOpen] = useState(opened);
  const confirmAction = useConfirmAction();

  const load = useCallback(async () => {
    try {
      const state = sourceAclOf(await sourceAclApi.get(workspaceId));
      setAcl(state);
      setProblem(state ? null : UNREADABLE);
    } catch (error) {
      setProblem({ text: (shown) => sourceAclRefusal(error, shown) });
    }
  }, [workspaceId]);
  useEffect(() => { void load(); }, [load]);

  const askChange = (target: boolean, reason: string, previewText: string) => confirmAction.ask({
    title: text(locale, `${target ? "Turn on" : "Turn off"} source permissions for this Workspace?`,
      `Quellberechtigungen für diesen Workspace ${target ? "einschalten" : "ausschalten"}?`),
    body: <><p>{previewText}</p><p>{text(locale, "The change is recorded in the audit log with your reason.",
      "Die Änderung wird mit Ihrer Begründung im Prüfprotokoll festgehalten.")}</p></>,
    confirmLabel: sourceAclAction(target, locale),
    tone: "neutral",
    run: async () => {
      try {
        await sourceAclApi.put(workspaceId, target, reason, false);
      } catch (error) {
        throw new Error(sourceAclRefusal(error, locale));
      }
      setOpen(false);
      await load();
    },
    done: sourceAclDoneText(target, locale),
  });

  return (
    <section className="admin-panel__card source-acl" aria-label={text(locale, "Source permissions", "Quellberechtigungen")} data-testid="source-acl">
      <SourceAclState acl={acl} problem={problem?.text(locale) ?? null} onChange={() => setOpen(true)} />
      {confirmAction.notice}
      {confirmAction.dialog}
      {open && acl ? (
        <SourceAclPanel workspaceId={workspaceId} acl={acl} onClose={() => setOpen(false)} onConfirm={askChange} />
      ) : null}
    </section>
  );
}

function SourceAclState({ acl, problem, onChange }: { acl: SourceAcl | null; problem: string | null; onChange: () => void }) {
  const locale = useLocale();
  const summary = acl ? sourceAclSummary(acl, locale) : null;
  return (
    <>
      <div className="source-acl__head">
        <div className="source-acl__title">
          <span>{sourceAclTitle(locale)}</span>
          {summary ? <StatusLabel label={summary.label} tone="neutral" testId="source-acl-state" /> : null}
        </div>
        {acl ? (
          <button type="button" className="admin-panel__action-btn" onClick={onChange} data-testid="source-acl-change">
            {text(locale, "Change", "Ändern")}
          </button>
        ) : null}
      </div>
      {summary ? (
        <div className="source-acl__lines">
          <p data-testid="source-acl-held-back">{summary.heldBack}</p>
          {summary.note ? <p className="admin-panel__muted">{summary.note}</p> : null}
        </div>
      ) : problem ? null : <p className="admin-panel__muted">{text(locale, "Reading…", "Wird geladen…")}</p>}
      {problem ? <p className="admin-panel__error" role="alert">{problem}</p> : null}
    </>
  );
}
