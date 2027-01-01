import { text, useLocale } from "../../../i18n/index";
import { groupFacts, kindTotals, targetWithoutSource, unlistedKinds } from "./changesModel";
import type { ChangesAnswer } from "./changesModel";
import { answerText, answerTitle, groupCountText, kindLabel, pageLimitText, pendingText } from "./changesText";
import { KnowledgeChangesFact } from "./KnowledgeChangesFact";
import "./changes.css";

type ResultProps = {
  answer: ChangesAnswer;
  busy: boolean;
  extractable: boolean;
  requested: boolean;
  pendingRevisions?: number;
  onExtract: () => void;
};

function MissingExtraction({ version, busy, extractable, requested, onExtract }: {
  version: string; busy: boolean; extractable: boolean; requested: boolean; onExtract: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      {requested ? (
        <div>{text(locale, "Extraction was requested. Choose Show changes again once it has finished.",
          "Die Extraktion wurde angefordert. Nach Abschluss erneut „Änderungen anzeigen“ wählen.")}</div>
      ) : null}
      {!requested && extractable ? (
        <div className="phase20-sources__actions">
          <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={onExtract}>
            {text(locale, `Extract version ${version}`, `Version ${version} extrahieren`)}
          </button>
        </div>
      ) : null}
      {!extractable ? (
        <div>{text(locale, "This installation cannot extract. Ask a platform operator to set it up.",
          "Diese Installation kann nicht extrahieren. Die Einrichtung übernimmt der Plattformbetrieb.")}</div>
      ) : null}
    </>
  );
}

// What limits a finished comparison: a target without a source, extraction still running, or a cut page.
function EvidenceLimits({ answer, pending }: { answer: ChangesAnswer; pending: number }) {
  const locale = useLocale();
  const limit = pageLimitText(locale, answer);
  const { asked, result } = answer;
  return (
    <>
      {targetWithoutSource(answer) ? (
        <div data-testid="changes-target-missing">
          {text(locale, `No source carries version ${asked.to} itself. Versions with sources: ${result.versions.join(", ")}.`,
            `Keine Quelle trägt die Version ${asked.to} selbst. Versionen mit Quellen: ${result.versions.join(", ")}.`)}
        </div>
      ) : null}
      {pending > 0 ? (
        <div data-testid="changes-pending">
          {text(locale, `This Workspace has ${pendingText(locale, pending)}, so the comparison may be incomplete.`,
            `In diesem Workspace: ${pendingText(locale, pending)}. Der Vergleich kann daher unvollständig sein.`)}
        </div>
      ) : null}
      {limit ? <div data-testid="changes-limit">{limit}</div> : null}
    </>
  );
}

export function KnowledgeChangesResult({ answer, busy, extractable, requested, pendingRevisions = 0, onExtract }: ResultProps) {
  const locale = useLocale();
  const { asked, result } = answer;
  const totals = kindTotals(answer);
  const unlisted = unlistedKinds(answer);
  const tone = result.state === "ok" ? "" : " phase20-sources__callout--attention";
  return (
    <>
      <div className={`phase20-sources__callout${tone}`} role="status" data-testid="changes-answer">
        <strong>{answerTitle(locale, answer)}</strong>
        <div>{answerText(locale, answer)}</div>
        {result.state === "not_extracted" ? (
          <MissingExtraction version={asked.to} busy={busy} extractable={extractable} requested={requested} onExtract={onExtract} />
        ) : null}
        {result.state === "ok" ? <EvidenceLimits answer={answer} pending={pendingRevisions} /> : null}
      </div>
      {groupFacts(result.facts).map((group) => (
        <section key={group.relation} className="user-edit-panel__section">
          <h3 className="user-edit-panel__section-label">
            {kindLabel(locale, group.relation)} · {groupCountText(locale, group.facts.length, totals?.byKind[group.relation])}
          </h3>
          <ul className="knowledge-changes__list">
            {group.facts.map((fact, index) => <KnowledgeChangesFact key={`${fact.citation}-${index}`} fact={fact} />)}
          </ul>
        </section>
      ))}
      {unlisted.length ? (
        <div className="admin-panel__hint" data-testid="changes-unlisted">
          {text(locale, "Counted in this range, but not on this page:", "In diesem Bereich gezählt, aber nicht auf dieser Seite:")}{" "}
          {unlisted.map((entry) => `${kindLabel(locale, entry.relation)} ${groupCountText(locale, entry.count, undefined)}`).join(" · ")}
        </div>
      ) : null}
    </>
  );
}
