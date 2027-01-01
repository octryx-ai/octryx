import { useState } from "react";

import { MarkdownRenderer } from "../../features/markdown/MarkdownRenderer";
import { RedactedText } from "../../features/redaction/RedactedText";
import { hasRedaction } from "../../features/transcripts/transcriptModel";
import { text, useLocale } from "../../i18n/index";
import { type DisplayItem } from "./transcriptEntryItems";
import { blockLabel, blockMeta, blockSummary } from "./transcriptText";

// One block of a transcript line (Full session transcripts). Messages show their text; thinking, tool
// calls, tool results and bookkeeping lines are folded and render their content only when opened, because one
// tool result can be several megabytes.

// A larger body is cut in the view (the stored line stays whole); "Show all" renders the rest.
const SHOWN_CHARS = 60_000;

function BlockBody({ value }: { value: string }) {
  const locale = useLocale();
  const [all, setAll] = useState(false);
  const cut = !all && value.length > SHOWN_CHARS;
  return (
    <>
      <pre className="transcript-block__pre"><RedactedText value={cut ? value.slice(0, SHOWN_CHARS) : value} /></pre>
      {cut ? (
        <button type="button" className="ds-link-button transcript-block__more" onClick={() => setAll(true)}>
          {text(locale, `Show all (${Math.round(value.length / 1000)}k characters)`, `Alles anzeigen (${Math.round(value.length / 1000)}k Zeichen)`)}
        </button>
      ) : null}
    </>
  );
}

function theme(): "dark" | "light" {
  if (typeof document === "undefined") return "dark";
  return document.documentElement.getAttribute("data-theme") === "light" ? "light" : "dark";
}

function Meta({ item }: { item: DisplayItem }) {
  return (
    <span className="transcript-block__meta">{blockMeta(useLocale(), item)}</span>
  );
}

export function TranscriptBlock({ item }: { item: DisplayItem }) {
  const [open, setOpen] = useState(!item.collapsed);
  const locale = useLocale();
  const label = blockLabel(locale, item);
  const summary = blockSummary(locale, item);
  const tone = item.error ? " transcript-block--error" : "";

  if (item.kind === "omitted") {
    return (
      <div className="transcript-block transcript-block--note" data-kind={item.kind}>
        <span className="transcript-block__label">{label}</span>
        {item.summary ? <span className="transcript-block__summary">{item.summary}</span> : null}
        <Meta item={item} />
      </div>
    );
  }

  if (item.kind === "user" || item.kind === "assistant") {
    return (
      <div className={`transcript-block transcript-block--message transcript-block--${item.kind}`} data-kind={item.kind}>
        <div className="transcript-block__head">
          <span className="transcript-block__label">{label}</span>
          <Meta item={item} />
        </div>
        {item.markdown && !hasRedaction(item.body) ? (
          <div className="transcript-block__markdown"><MarkdownRenderer content={item.body} theme={theme()} images="same-origin" /></div>
        ) : (
          <div className="transcript-block__text"><RedactedText value={item.body} /></div>
        )}
      </div>
    );
  }

  return (
    <details className={`transcript-block transcript-block--fold${tone}`} data-kind={item.kind} open={open}
      onToggle={(event) => setOpen((event.currentTarget as HTMLDetailsElement).open)}>
      <summary className="transcript-block__head">
        <span className="tool-inline__badge transcript-block__badge">{label}</span>
        {summary ? <span className="transcript-block__summary"><RedactedText value={summary} /></span> : null}
        {item.error ? <span className="tool-inline__status tool-inline__status--error">{text(locale, "failed", "fehlgeschlagen")}</span> : null}
        <Meta item={item} />
      </summary>
      {open ? (item.body ? <BlockBody value={item.body} /> : <p className="transcript-block__empty">{text(locale, "No content.", "Kein Inhalt.")}</p>) : null}
    </details>
  );
}
