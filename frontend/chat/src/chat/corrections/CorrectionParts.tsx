import { useEffect, useRef } from "react";

import { formatLocaleDate, localTimeZone, text, useLocale } from "../../i18n/index";
import { failureText } from "./correctionModel";
import type { EvidenceSource } from "./correctionsApi";
import type { EvidenceState } from "./useAnswerCorrections";

/** Takes the focus when the step before it, and the control that held the focus, are gone. */
export function StepHeading({ children }: { children: string }) {
  const heading = useRef<HTMLHeadingElement>(null);
  useEffect(() => {
    if (document.activeElement === document.body) heading.current?.focus();
  }, []);
  return <h3 ref={heading} tabIndex={-1} className="answer-correction__heading">{children}</h3>;
}

/** The source's own date and scope. What the source does not state is left out. */
function EvidenceSourceNote({ source }: { source: EvidenceSource | null }) {
  const locale = useLocale();
  const date = source?.changedAt ? formatLocaleDate(locale, source.changedAt, localTimeZone(), "") : "";
  const products = source?.products.join(", ");
  const facts = [
    date && text(locale, `Source changed ${date}`, `Quelle geändert: ${date}`),
    products && text(locale, `Applies to ${products}`, `Gilt für ${products}`),
    source?.version && text(locale, `Version ${source.version}`, `Version ${source.version}`),
  ].filter(Boolean);
  return facts.length
    ? <p className="answer-correction__note" data-testid="correction-evidence-source">{facts.join(" · ")}</p>
    : null;
}

export function EvidenceSnippet({ evidence, source }: { evidence: EvidenceState; source: EvidenceSource | null }) {
  const locale = useLocale();
  if (evidence.loading) {
    return <p className="answer-correction__note" role="status">{text(locale, "Loading evidence…", "Beleg wird geladen…")}</p>;
  }
  if (evidence.failure) {
    return (
      <div className="answer-correction__error" role="alert">
        <span>{failureText(locale, evidence.failure)}</span>
        <button type="button" className="ds-btn ds-btn--sm" onClick={evidence.retry}>
          {text(locale, "Try again", "Erneut versuchen")}
        </button>
      </div>
    );
  }
  if (evidence.text === null) return null;
  if (!evidence.text.trim()) {
    return <p className="answer-correction__note">{text(locale, "This source has no readable text.", "Diese Quelle hat keinen lesbaren Text.")}</p>;
  }
  return (
    <>
      <blockquote className="answer-correction__quote" role="group" tabIndex={0} data-testid="correction-evidence"
        aria-label={text(locale, "Evidence", "Beleg")}>{evidence.text}</blockquote>
      <EvidenceSourceNote source={source} />
    </>
  );
}
