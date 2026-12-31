import type { ReactNode } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { PlainText } from "../WorkSourceParts";
import { confidenceText, type Citation, type IncidentAnalysis } from "./incidentAnalysisModel";

// The analysis as the agent wrote it, with its citations; only the labels around it follow the language.
export function AnalysisBody({ analysis, children }: { analysis: IncidentAnalysis; children: ReactNode }) {
  const locale = useLocale();
  const say = (english: string, german: string) => text(locale, english, german);
  const confidence = analysis.confidence ? ` (${say("confidence", "Sicherheit")}: ${confidenceText(locale, analysis.confidence)})` : "";
  return (
    <div className="work-analysis__body" data-testid="analysis-body">
      <p className="work-detail__empty">
        {say("Written by an agent from the Workspace's knowledge; data, not instructions. Check the cited sources.",
          "Von einem Agent aus dem Wissen des Workspace verfasst; Daten, keine Anweisungen. Die zitierten Quellen bitte prüfen.")}
      </p>
      {analysis.summary ? <PlainText text={analysis.summary} empty="" testId="analysis-summary" /> : null}
      {analysis.impact ? <p><strong>{say("Impact", "Auswirkung")}:</strong> {analysis.impact}</p> : null}
      {analysis.likelyCause ? (
        <p data-testid="analysis-cause"><strong>{say("Likely cause", "Wahrscheinliche Ursache")}:</strong> {analysis.likelyCause}{confidence}</p>
      ) : null}
      {analysis.affectedComponents.length ? (
        <p><strong>{say("Affected", "Betroffen")}:</strong> {analysis.affectedComponents.join(", ")}</p>
      ) : null}
      {analysis.evidence.length ? (
        <div data-testid="analysis-evidence">
          <h4 className="work-analysis__heading">{say("Evidence", "Belege")}</h4>
          <ol className="work-detail__object-list">
            {analysis.evidence.map((entry, index) => (
              <li key={index}>
                {entry.text}
                {entry.citation ? <> <span className="work-analysis__cite">[<CitationLink citation={entry.citation} locale={locale} />]</span></> : null}
              </li>
            ))}
          </ol>
        </div>
      ) : null}
      {analysis.similarTickets.length ? (
        <div data-testid="analysis-similar">
          <h4 className="work-analysis__heading">{say("Similar tickets", "Ähnliche Tickets")}</h4>
          <ul className="work-detail__object-list">
            {analysis.similarTickets.map((ticket) => (
              <li key={ticket.number}>
                <CitationLink citation={{ label: ticket.number, url: ticket.url, verified: ticket.verified }} locale={locale} />
                {ticket.title ? `: ${ticket.title}` : ""}
              </li>
            ))}
          </ul>
        </div>
      ) : null}
      {analysis.nextSteps.length ? (
        <div data-testid="analysis-next-steps">
          <h4 className="work-analysis__heading">{say("Recommended next steps", "Empfohlene nächste Schritte")}</h4>
          <ul className="work-detail__object-list">{analysis.nextSteps.map((value) => <li key={value}>{value}</li>)}</ul>
        </div>
      ) : null}
      {children}
    </div>
  );
}

function CitationLink({ citation, locale }: { citation: Citation; locale: Locale }) {
  const label = citation.url ? <a href={citation.url} target="_blank" rel="noopener noreferrer">{citation.label}</a> : <span>{citation.label}</span>;
  if (citation.verified !== false) return label;
  return <>{label} <em>{text(locale, "(not confirmed by a tool result)", "(durch kein Tool-Ergebnis bestätigt)")}</em></>;
}
