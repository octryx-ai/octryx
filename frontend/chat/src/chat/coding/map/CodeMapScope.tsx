import { useId, useMemo } from "react";

import { text, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import type { WorkspaceSummary } from "./api";
import { canStartFrom, selectionLimit, shortRevision } from "./codeMapModel";
import { repositoryStateTone, repositoryStateWord, warningWord } from "./codeMapWords";
import { labelOf, repositoryLabels } from "./repositoryNames";

export type SearchKind = "symbol" | "path";

type CodeMapScopeProps = {
  summary: WorkspaceSummary;
  selected: string[];
  originId: string;
  kind: SearchKind;
  term: string;
  onSelected: (ids: string[]) => void;
  onOrigin: (id: string) => void;
  onKind: (kind: SearchKind) => void;
  onTerm: (term: string) => void;
  onSearch: () => void;
  onReload: () => void;
};

export function CodeMapScope(props: CodeMapScopeProps) {
  return <><RepositoryChoice {...props} /><StartSearch {...props} /></>;
}

export function RepositoryChoice({ summary, selected, onSelected, onReload }: Pick<CodeMapScopeProps, "summary" | "selected" | "onSelected" | "onReload">) {
  const locale = useLocale();
  const { repositories, coverage } = summary;
  const labels = useMemo(() => repositoryLabels(repositories), [repositories]);
  const missing = coverage.unavailable_repository_ids.length;
  const skipped = coverage.skipped_repository_ids.length;
  const toggle = (id: string) => onSelected(repositories.map((item) => item.id)
    .filter((item) => (item === id ? !selected.includes(id) : selected.includes(item))));
  return (
    <fieldset className="code-map__scope">
      <legend>{text(locale, "Repositories to look at", "Zu betrachtende Repositories")}</legend>
      <div className="code-map__row">
        <span data-testid="code-map-scope-count">{text(locale, `${selected.length} of ${repositories.length} selected`,
          `${selected.length} von ${repositories.length} ausgewählt`)}</span>
        <button type="button" className="code-map__button" disabled={selected.length === repositories.length}
          onClick={() => onSelected(repositories.map((item) => item.id))}>{text(locale, "Select all", "Alle auswählen")}</button>
        <button type="button" className="code-map__button" disabled={!selected.length}
          onClick={() => onSelected([])}>{text(locale, "Select none", "Keine auswählen")}</button>
        <button type="button" className="code-map__button" onClick={onReload}>{text(locale, "Reload", "Neu laden")}</button>
      </div>
      <ul className="code-map__repositories">
        {repositories.map((item) => ({ ...item, label: labelOf(labels, item.id) })).map(({ label, ...item }) => (
          <li key={item.id}>
            <label className="code-map__repository">
              <input type="checkbox" className="code-map__check" checked={selected.includes(item.id)} onChange={() => toggle(item.id)} />
              <span className="code-map__repository-text">
                {/* The full name below the short label also names the checkbox. */}
                {label.short === label.full ? <strong>{label.full}</strong> : <>
                  <strong aria-hidden="true">{label.short}</strong>
                  <span className="code-map__muted">{label.full}</span>
                </>}
                <span className="code-map__muted">
                  {item.revision ? <code title={item.revision}>{shortRevision(item.revision)}</code>
                    : text(locale, "Revision unknown", "Revision unbekannt")}
                </span>
              </span>
              <StatusLabel label={repositoryStateWord(locale, item.state)} tone={repositoryStateTone(item.state)}
                title={item.warnings.map((code) => warningWord(locale, code)).join(" ")} />
            </label>
          </li>
        ))}
      </ul>
      {missing ? <p className="code-map__muted">{text(locale, `Not available: ${missing}`, `Nicht verfügbar: ${missing}`)}</p> : null}
      {skipped ? <p className="code-map__muted">{text(locale, `Not included, because one request has a limit: ${skipped}`,
        `Nicht enthalten, weil eine Anfrage begrenzt ist: ${skipped}`)}</p> : null}
    </fieldset>
  );
}

function StartSearch({ summary, selected, originId, kind, term, onOrigin, onKind, onTerm, onSearch }: CodeMapScopeProps) {
  const locale = useLocale();
  const hintId = useId();
  const labels = useMemo(() => repositoryLabels(summary.repositories), [summary.repositories]);
  // A closed list on a phone only shows the start of the text.
  const optionName = (id: string) => {
    const { short, full } = labelOf(labels, id);
    return short === full ? full : `${short} · ${full}`;
  };
  const choices = summary.repositories.filter((item) => selected.includes(item.id) && canStartFrom(item));
  const origin = choices.find((item) => item.id === originId);
  const limit = selectionLimit(summary);
  const tooMany = selected.length > limit;
  return (
    <form className="code-map__search" role="search" aria-label={text(locale, "Start of the change", "Start der Änderung")}
      onSubmit={(event) => { event.preventDefault(); onSearch(); }}>
      <label className="code-map__control">
        <span>{text(locale, "Change starts in", "Änderung beginnt in")}</span>
        <select className="code-map__input" value={originId} disabled={!choices.length} onChange={(event) => onOrigin(event.target.value)}>
          {choices.length ? null : <option value="">–</option>}
          {choices.map((item) => <option key={item.id} value={item.id}>{optionName(item.id)}</option>)}
        </select>
      </label>
      <label className="code-map__control">
        <span>{text(locale, "Search for", "Suchen nach")}</span>
        <select className="code-map__input" value={kind} onChange={(event) => onKind(event.target.value === "path" ? "path" : "symbol")}>
          <option value="symbol">{text(locale, "Symbol or route", "Symbol oder Route")}</option>
          <option value="path">{text(locale, "File", "Datei")}</option>
        </select>
      </label>
      <label className="code-map__control code-map__control--wide">
        <span>{kind === "path" ? text(locale, "File path", "Dateipfad") : text(locale, "Exact name", "Exakter Name")}</span>
        <input type="search" className="code-map__input" value={term} autoComplete="off" spellCheck={false}
          aria-describedby={hintId} onChange={(event) => onTerm(event.target.value)} />
      </label>
      <button type="submit" className="code-map__button code-map__button--main" disabled={!origin || tooMany || !term.trim()}>
        {text(locale, "Show impact", "Auswirkung zeigen")}
      </button>
      {tooMany ? (
        <p className="code-map__hint" role="status" data-testid="code-map-too-many">
          {text(locale, `One analysis covers at most ${limit} repositories. Selected: ${selected.length}. Narrow the selection above.`,
            `Eine Analyse umfasst höchstens ${limit} Repositories. Ausgewählt: ${selected.length}. Schränken Sie die Auswahl oben ein.`)}
        </p>
      ) : null}
      <p id={hintId} className="code-map__muted code-map__hint">
        {!origin ? text(locale, "Select at least one indexed repository to start from.",
          "Wählen Sie mindestens ein indexiertes Repository als Start.")
          : kind === "path" ? text(locale, "The full path from the root of the repository.", "Der vollständige Pfad ab dem Stamm des Repositorys.")
            : text(locale, "The name, qualified name or route as written in the code.",
              "Der Name, qualifizierte Name oder die Route wie im Code geschrieben.")}
        {origin?.revision ? <> {text(locale, "Revision:", "Revision:")} <code>{origin.revision}</code></> : null}
      </p>
    </form>
  );
}
