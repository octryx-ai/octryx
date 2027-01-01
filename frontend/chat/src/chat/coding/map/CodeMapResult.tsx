import type { RefObject } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import type { GraphRepository, ImpactCandidate, ImpactNode, WorkspaceImpact } from "./api";
import { nodeLabel, placeLabel, shortRevision } from "./codeMapModel";
import { CodeMapDiagram } from "./CodeMapDiagram";
import { AffectedFiles, LinkedTests, ResultGaps } from "./CodeMapEvidence";
import { statusWords, typeWord } from "./codeMapWords";
import type { ImpactStart, ImpactState } from "./useCodeMap";

type StartHandler = (start: ImpactStart, trail: ImpactStart[]) => void;

type CodeMapResultProps = {
  review?: boolean;
  changed?: ReadonlySet<string>;
  rootRef: RefObject<HTMLDivElement>;
  state: ImpactState;
  repositories: Pick<GraphRepository, "id" | "name">[];
  onRetry: StartHandler;
  onBack: StartHandler;
  onReload: () => void;
  onChoose: (candidate: ImpactCandidate, trail: ImpactStart[]) => void;
  onFollow: (node: ImpactNode, trail: ImpactStart[]) => void;
};

const ANALYZED = ["ready", "partial", "truncated"];

export function CodeMapResult(props: CodeMapResultProps) {
  const { rootRef, state, repositories, onRetry, onBack, onReload, onChoose, onFollow } = props;
  const locale = useLocale();
  const repositoryName = (id: string) => repositories.find((item) => item.id === id)?.name ?? id;
  return (
    <div ref={rootRef} tabIndex={-1} className="code-map__result" aria-busy={state.phase === "loading"}>
      <p className={state.phase === "ready" ? "ds-visually-hidden" : "code-map__live"} role="status">{announcement(locale, state)}</p>
      {state.phase !== "idle" && state.trail.length ? <Trail state={state} onBack={onBack} /> : null}
      {state.phase === "error" ? (
        <div className="code-map__note code-map__note--problem" role="alert">
          <p>{text(locale, "The impact could not be read. It is unknown.", "Die Auswirkung konnte nicht gelesen werden. Sie ist unbekannt.")}</p>
          {state.detail ? <p className="code-map__detail">{state.detail}</p> : null}
          <button type="button" className="code-map__button" onClick={() => onRetry(state.start, state.trail)}>
            {text(locale, "Try again", "Erneut versuchen")}</button>
        </div>
      ) : null}
      {state.phase === "ready" ? (
        <>
          <Verdict fileSearch={Boolean(state.start.selection.path)} impact={state.impact} label={state.start.label} repositoryName={repositoryName} onReload={onReload} />
          {state.impact.candidates.length ? (
            <Candidates impact={state.impact} onChoose={(candidate) => onChoose(candidate, state.trail)} />
          ) : null}
          {ANALYZED.includes(state.impact.status) ? (
            <>
              <CodeMapDiagram key={state.run} review={props.review} changed={props.changed} impact={state.impact} repositoryName={repositoryName}
                onFollow={(node) => onFollow(node, [...state.trail, state.start])} />
              <AffectedFiles impact={state.impact} repositoryName={repositoryName} />
              <LinkedTests impact={state.impact} repositoryName={repositoryName} />
            </>
          ) : null}
          <ResultGaps impact={state.impact} repositoryName={repositoryName} />
        </>
      ) : null}
    </div>
  );
}

function announcement(locale: Locale, state: ImpactState): string {
  if (state.phase === "idle") {
    return text(locale, "Search for a symbol or file to see what depends on it.",
      "Suchen Sie ein Symbol oder eine Datei, um zu sehen, was davon abhängt.");
  }
  if (state.phase === "loading") return text(locale, `Reading the impact of ${state.start.label}…`, `Auswirkung von ${state.start.label} wird gelesen…`);
  if (state.phase === "error") return "";
  return statusWords(locale, state.impact.status).label;
}

function Trail({ state, onBack }: { state: Exclude<ImpactState, { phase: "idle" }>; onBack: StartHandler }) {
  const locale = useLocale();
  return (
    <nav className="code-map__trail" aria-label={text(locale, "Followed starts", "Verfolgte Starts")}>
      <ol>
        {state.trail.map((start, index) => (
          <li key={index}>
            <button type="button" className="code-map__button" onClick={() => onBack(start, state.trail.slice(0, index))}
              aria-label={text(locale, `Back to ${start.label}`, `Zurück zu ${start.label}`)}>{start.label}</button>
          </li>
        ))}
        <li aria-current="step">{state.start.label}</li>
      </ol>
    </nav>
  );
}

function verdictSentence(locale: Locale, impact: WorkspaceImpact, label: string, fileSearch: boolean): string {
  const files = impact.affected_files.length;
  const repositories = new Set(impact.affected_files.map((file) => file.repository)).size;
  if (files) {
    return text(locale,
      `A change to ${label} can affect ${files} ${files === 1 ? "file" : "files"} in ${repositories} ${repositories === 1 ? "repository" : "repositories"}.`,
      `Eine Änderung an ${label} kann ${files} ${files === 1 ? "Datei" : "Dateien"} in ${repositories} ${repositories === 1 ? "Repository" : "Repositories"} betreffen.`);
  }
  if (fileSearch) return impact.status === "ready"
    ? text(locale, `No other indexed file depends on ${label}.`, `Keine andere indexierte Datei hängt von ${label} ab.`)
    : text(locale, `No other file was found for ${label}. The result is incomplete.`,
      `Für ${label} wurde keine weitere Datei gefunden. Das Ergebnis ist unvollständig.`);
  return impact.status === "ready"
    ? text(locale, `Nothing in the indexed code depends on ${label}.`, `Im indexierten Code hängt nichts von ${label} ab.`)
    : text(locale, `No dependent of ${label} was found, but the result is incomplete. This does not show that a change is safe.`,
      `Es wurde nichts gefunden, das von ${label} abhängt, das Ergebnis ist aber unvollständig. Es belegt nicht, dass eine Änderung sicher ist.`);
}

function Verdict({ fileSearch, impact, label, repositoryName, onReload }: {
  fileSearch: boolean; impact: WorkspaceImpact; label: string; repositoryName: (id: string) => string; onReload: () => void;
}) {
  const locale = useLocale();
  const words = statusWords(locale, impact.status);
  const mustReload = impact.status === "revision_mismatch" || impact.status === "node_not_loaded";
  return (
    <header className="code-map__verdict" data-testid="code-map-verdict">
      <h2>{ANALYZED.includes(impact.status) ? verdictSentence(locale, impact, label, fileSearch) : label}</h2>
      <p><StatusLabel label={words.label} tone={words.tone} testId="code-map-status" /> {words.hint}</p>
      <p className="code-map__muted">
        {repositoryName(impact.repository_id)}
        {impact.revision ? <> · <code title={impact.revision}>{shortRevision(impact.revision)}</code></> : null}
      </p>
      {mustReload ? <button type="button" className="code-map__button" onClick={onReload}>
        {text(locale, "Reload the code map", "Codekarte neu laden")}</button> : null}
    </header>
  );
}

function Candidates({ impact, onChoose }: { impact: WorkspaceImpact; onChoose: (candidate: ImpactCandidate) => void }) {
  const locale = useLocale();
  return (
    <section className="code-map__section" aria-label={text(locale, "Matches", "Treffer")}>
      <ul className="code-map__candidates">
        {impact.candidates.map((candidate) => (
          <li key={candidate.id}>
            <button type="button" className="code-map__node" onClick={() => onChoose(candidate)}>
              <span className="code-map__muted">{typeWord(locale, candidate.node_type)}</span>
              <strong>{nodeLabel(candidate)}</strong>
              <code>{placeLabel(candidate.path, candidate.line_start)}</code>
            </button>
          </li>
        ))}
      </ul>
      {impact.truncated ? <p className="code-map__muted">{text(locale, "There are more matches. Search for a qualified name to narrow them down.",
        "Es gibt weitere Treffer. Suchen Sie nach einem qualifizierten Namen, um sie einzugrenzen.")}</p> : null}
    </section>
  );
}
