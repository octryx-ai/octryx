import type { ReactNode } from "react";

import { formatLocaleNumber, text, useLocale, type Locale } from "../../../i18n/index";
import { statusWords } from "./codeMapWords";
import type { RepositoryLabels } from "./repositoryNames";
import { MARK_KINDS, type ImpactView, type Inspection, type Located, type MarkKind, type Marks } from "./systemMapImpact";
import type { Place } from "./systemMapModel";
import { CoverageNote } from "./WholeChangeControls";
import type { WholeImpact } from "./wholeChangeImpact";

// The signs differ in shape, so no meaning depends on the color. A check mark would suggest a passed test.
const SIGNS: Record<MarkKind, string> = { changed: "±", affected: "!", test: "T" };
const MARK_LIMIT = 99;

function kindWord(locale: Locale, kind: MarkKind) {
  if (kind === "changed") return text(locale, "Changed", "Geändert");
  return kind === "affected" ? text(locale, "May be affected", "Möglicherweise betroffen") : text(locale, "Test candidates", "Testkandidaten");
}

/** Fits a third of a phone. The visible label also names the control. */
function shortKindWord(locale: Locale, kind: MarkKind) {
  if (kind === "affected") return text(locale, "Possible", "Möglich");
  return kind === "test" ? text(locale, "Tests", "Tests") : kindWord(locale, kind);
}

function markWord(locale: Locale, kind: MarkKind, count: number) {
  const number = formatLocaleNumber(locale, count);
  const one = count === 1;
  if (kind === "changed") return text(locale, `${number} changed ${one ? "file" : "files"}`, `${number} geänderte ${one ? "Datei" : "Dateien"}`);
  if (kind === "affected") {
    return text(locale, `${number} ${one ? "file" : "files"} may be affected`, `${number} ${one ? "Datei" : "Dateien"} möglicherweise betroffen`);
  }
  return text(locale, `${number} ${one ? "file" : "files"} with test candidates`, `${number} ${one ? "Datei" : "Dateien"} mit Testkandidaten`);
}

/** Small signs for a file, or signs with the number of files for everything that holds files. */
export function ImpactMarks({ marks, single = false }: { marks?: Marks; single?: boolean }) {
  const locale = useLocale();
  const kinds = MARK_KINDS.filter((kind) => marks?.[kind]);
  if (!marks || !kinds.length) return null;
  return (
    <span className="system-map__marks" data-testid="system-marks">
      {kinds.map((kind) => {
        const word = single ? kindWord(locale, kind) : markWord(locale, kind, marks[kind]);
        const count = marks[kind] > MARK_LIMIT ? `${MARK_LIMIT}+` : String(marks[kind]);
        return (
          <span key={kind} className={`system-map__mark is-${kind}`} title={word}>
            <span aria-hidden="true">{single ? SIGNS[kind] : `${SIGNS[kind]} ${count}`}</span>
            <span className="ds-visually-hidden">{` ${word}. `}</span>
          </span>
        );
      })}
    </span>
  );
}

function inspectionWord(locale: Locale, { state, status }: Inspection, whole: boolean) {
  if (whole && state === "none") {
    return text(locale, "No visible changed file matches an indexed commit. The impact is unknown.",
      "Keine sichtbare geänderte Datei passt zu einem indexierten Commit. Die Auswirkungen sind unbekannt.");
  }
  if (whole && (state === "unavailable" || state === "stale")) {
    return text(locale, "The impact of the whole change is not available. It is unknown.",
      "Die Auswirkungen der gesamten Änderung sind nicht verfügbar. Sie sind unbekannt.");
  }
  switch (state) {
    case "none": return text(locale, "No file is inspected yet, so affected files and test candidates are unknown.",
      "Noch keine Datei untersucht. Betroffene Dateien und Testkandidaten sind daher unbekannt.");
    case "pending": return text(locale, "Reading the impact…", "Auswirkung wird gelesen…");
    case "unavailable": return text(locale, "No impact is available for this inspection. It is unknown.",
      "Für diese Untersuchung ist keine Auswirkung verfügbar. Sie ist unbekannt.");
    case "stale": return text(locale, "This inspection belongs to another revision or workspace than the map, so its impact is not shown.",
      "Diese Untersuchung gehört zu einer anderen Revision oder einem anderen Arbeitsbereich als die Karte. Ihre Auswirkung wird nicht gezeigt.");
    default: {
      if (status === "partial") return text(locale, "Partial result. More files may be affected.", "Teilergebnis. Weitere Dateien können betroffen sein.");
      const { label, hint } = statusWords(locale, status);
      return `${label}. ${hint}`;
    }
  }
}

function gapWord(locale: Locale, kind: MarkKind, { otherRevision, missing }: Located) {
  const total = otherRevision + missing;
  const number = formatLocaleNumber(locale, total);
  const other = formatLocaleNumber(locale, otherRevision);
  const reason = otherRevision ? text(locale, ` (${other} from another revision)`, ` (${other} aus einer anderen Revision)`) : "";
  return text(locale, `${kindWord(locale, kind)}: ${number} ${total === 1 ? "path is" : "paths are"} not on this map${reason}.`,
    `${kindWord(locale, kind)}: ${number} ${total === 1 ? "Pfad ist" : "Pfade sind"} nicht auf dieser Karte${reason}.`);
}

/** The state in a few words. The full sentence is one step away in the same disclosure. */
function stateWord(locale: Locale, { state, status }: Inspection) {
  if (state === "pending") return text(locale, "Reading the impact…", "Auswirkung wird gelesen…");
  return state === "shown" || state === "failed" ? statusWords(locale, status).label
    : text(locale, "Impact unknown", "Auswirkungen unbekannt");
}

/** What the map does not cover, independent of the change. */
export type MapNotice = { label: string; hint: string };

function ImpactStatus({ inspection, label, whole, incompleteDiff, notice, gaps, labels }: {
  labels: RepositoryLabels; inspection: Inspection; label?: string; whole?: WholeImpact; incompleteDiff?: boolean; notice?: MapNotice; gaps: string[];
}) {
  const locale = useLocale();
  const { state, status } = inspection;
  const coverage = whole && (whole.result || state === "none") ? whole.coverage : null;
  const caveats = [
    incompleteDiff ? text(locale, "Changes incomplete", "Änderungen unvollständig") : null,
    notice?.label,
    gaps.length ? text(locale, "Some paths not on this map", "Pfade fehlen auf der Karte") : null,
  ].filter(Boolean);
  const complete = state === "shown" && status === "ready";
  const headline = [
    // "Complete" must not stand next to a known gap.
    complete && caveats.length ? null : stateWord(locale, inspection),
    ...caveats,
    coverage ? text(locale, `${formatLocaleNumber(locale, coverage.analyzed)} of ${formatLocaleNumber(locale, coverage.files)} files analyzed`,
      `${formatLocaleNumber(locale, coverage.analyzed)} von ${formatLocaleNumber(locale, coverage.files)} Dateien analysiert`) : null,
  ].filter(Boolean).join(" · ");
  const caution = state !== "pending" && !(complete && !caveats.length);
  return (
    <>
      {/* A closed disclosure is not announced, so changes of the state are spoken from here. */}
      <p role="status" className="ds-visually-hidden">{headline}</p>
      <details className={`system-map__status${caution ? " is-caution" : ""}`} open={["none", "unavailable", "stale", "failed"].includes(state)}>
        <summary>{headline}</summary>
        <div className="system-map__status-text">
          {whole ? (
            <p><strong>{text(locale, "Impact and tests for the whole change", "Auswirkungen und Tests für die gesamte Änderung")}</strong></p>
          ) : state !== "none" ? (
            <p>
              <strong>{text(locale, "Impact and tests for", "Auswirkungen und Tests für")}</strong>{" "}
              <code>{label}</code>
            </p>
          ) : null}
          <p>{inspectionWord(locale, inspection, Boolean(whole))}</p>
          {incompleteDiff ? (
            <p>{text(locale, "Some changes are unavailable. The changed file count may be incomplete.",
              "Einige Änderungen sind nicht verfügbar. Die Anzahl geänderter Dateien kann unvollständig sein.")}</p>
          ) : null}
          {notice ? <p>{notice.label}. {notice.hint}</p> : null}
          {whole && coverage ? <CoverageNote whole={whole} labels={labels} /> : null}
          {gaps.length ? <ul className="system-map__muted">{gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul> : null}
        </div>
      </details>
    </>
  );
}

/** Legend, filter and way to every marked file at once. `children` draws the bounded list of the chosen kind. */
export function ImpactSummary({ impact, label, kind, onKind, children, incompleteDiff, whole, notice, labels }: {
  labels: RepositoryLabels;
  notice?: MapNotice;
  incompleteDiff?: boolean;
  whole?: WholeImpact;
  impact: ImpactView; label?: string; kind: MarkKind | null; onKind: (kind: MarkKind | null) => void;
  children: (places: Place[], label: string) => ReactNode;
}) {
  const locale = useLocale();
  const { found, inspection } = impact;
  const chosen = kind ? found[kind] : undefined;
  const gaps = MARK_KINDS.flatMap((item) => {
    const located = found[item];
    return located && located.otherRevision + located.missing ? [gapWord(locale, item, located)] : [];
  });
  return (
    <section className="system-map__impact" aria-label={text(locale, "Changes and impact", "Änderungen und Auswirkungen")}>
      <div className="system-map__metrics" role="group" aria-label={text(locale, "Show marked files", "Markierte Dateien zeigen")}>
        {MARK_KINDS.map((item) => {
          const located = found[item];
          if (!located) return null;
          const content = (
            <>
              <span className={`system-map__mark is-${item}`} aria-hidden="true">{SIGNS[item]}</span>
              <span className="system-map__short">{shortKindWord(locale, item)}</span>
              <span className="system-map__full">{kindWord(locale, item)}</span>
              {" "}<strong>{formatLocaleNumber(locale, located.places.length)}</strong>
            </>
          );
          return located.places.length ? (
            <button key={item} type="button" className="system-map__button system-map__chip" aria-pressed={item === kind}
              aria-description={markWord(locale, item, located.places.length)} title={kindWord(locale, item)} onClick={() => onKind(item === kind ? null : item)}>{content}</button>
          ) : <span key={item} className="system-map__chip is-empty" title={kindWord(locale, item)}>{content}</span>;
        })}
      </div>
      <ImpactStatus labels={labels} inspection={inspection} label={label} whole={whole} incompleteDiff={incompleteDiff} notice={notice} gaps={gaps} />
      {kind && chosen ? (
        <div className="system-map__results">
          {kind === "test" ? <p className="system-map__muted">{text(locale, "Suggested from the code, not measured test coverage.",
            "Aus dem Code abgeleitet, keine gemessene Testabdeckung.")}</p> : null}
          {children(chosen.places, kindWord(locale, kind))}
        </div>
      ) : null}
    </section>
  );
}
