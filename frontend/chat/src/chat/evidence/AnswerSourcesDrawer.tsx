import type { RefObject } from "react";
import { CitationList } from "./CitationList";
import type { CitationOverview } from "./citationRows";

/** The right-side drawer with the sources one answer cites. */
export function AnswerSourcesDrawer({ dialog, titleId, overview, focusUrl, onClosed }: {
  dialog: RefObject<HTMLDialogElement>; titleId: string; overview: CitationOverview; focusUrl: string | null; onClosed: () => void;
}) {
  const close = () => dialog.current?.close();
  return (
    <dialog ref={dialog} className="answer-sources__dialog" aria-labelledby={titleId}
      onClose={onClosed}
      onClick={(event) => { if (event.target === dialog.current) close(); }}>
      <div className="answer-sources__heading">
        <h2 id={titleId}>Sources &amp; evidence</h2>
        <button type="button" className="answer-sources__close" onClick={close} aria-label="Close sources">
          <svg viewBox="0 0 20 20" aria-hidden="true"><path d="M5 5l10 10M15 5L5 15" /></svg>
        </button>
      </div>
      <p className="answer-sources__muted">
        Evidence links point to workspace knowledge; all other links are unverified. Neither kind confirms that a
        statement is correct. Opening a source uses your own permissions.
      </p>
      <section className="answer-sources__section" aria-label="Cited sources">
        <CitationList rows={overview.rows} focusUrl={focusUrl} />
        {overview.excluded > 0 ? <p className="answer-sources__muted">{overview.excluded} unsafe or unsupported links are not listed.</p> : null}
        {overview.truncated ? <p className="answer-sources__muted">Only the first 100 links of the answer are listed.</p> : null}
      </section>
    </dialog>
  );
}
