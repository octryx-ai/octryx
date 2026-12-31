import { useId, useRef } from "react";
import { SegmentedTabs } from "../../../layout/SegmentedTabs";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import { RepositoryName } from "./RepositoryName";
import { labelOf, type RepositoryLabels } from "./repositoryNames";
import { Paged } from "./SystemMapDetails";
import type { MapImpact } from "./systemMapImpact";
import type { MissingFile, WholeImpact } from "./wholeChangeImpact";

/** Chooses what the marks on the map describe. */
export function ImpactScopeSwitch({ whole, onWhole, onRetry }: {
  whole: boolean; onWhole: (whole: boolean) => void; onRetry?: () => void;
}) {
  const locale = useLocale();
  const prefix = useId();
  const target = useRef<HTMLDivElement>(null);
  return (
    <div className="code-map__row code-map__target" ref={target}>
      <SegmentedTabs label={text(locale, "Show impact of", "Auswirkungen zeigen für")} size="small" idPrefix={prefix}
        value={whole ? "whole" : "file"} onChange={(key) => onWhole(key === "whole")} tabs={[
          { key: "whole", label: text(locale, "Whole change", "Gesamte Änderung") },
          { key: "file", label: text(locale, "Current file", "Aktuelle Datei") },
        ]} />
      {onRetry ? <button type="button" className="code-map__button" onClick={() => {
        target.current?.querySelector<HTMLButtonElement>('[aria-selected="true"]')?.focus();
        onRetry();
      }}>{text(locale, "Try again", "Erneut versuchen")}</button> : null}
    </div>
  );
}

/** How many of the displayed files the marks are based on, and which others are missing for what reason. */
export function CoverageNote({ whole: { coverage, missing }, labels }: { whole: WholeImpact; labels: RepositoryLabels }) {
  const locale = useLocale();
  const number = (value: number) => formatLocaleNumber(locale, value);
  const gaps: [number, string, MissingFile[]?][] = [
    [coverage.notSelected, text(locale, "Outside the selected repositories", "Außerhalb der gewählten Repositories"), missing?.notSelected],
    [coverage.notIndexed, text(locale, "No index for this commit", "Kein Index für diesen Commit"), missing?.notIndexed],
    [coverage.skipped, text(locale, "Not analyzed", "Nicht analysiert"), missing?.skipped],
    [coverage.otherRepositories, text(locale, "Other repositories in this run, not shown in the diff", "Weitere Repositories dieses Laufs, nicht im Diff gezeigt")],
  ];
  return (
    <>
      <p>{text(locale, `Visible changed files analyzed: ${number(coverage.analyzed)} of ${number(coverage.files)}`,
        `Sichtbare geänderte Dateien analysiert: ${number(coverage.analyzed)} von ${number(coverage.files)}`)}</p>
      {gaps.some(([count]) => count) ? (
        <ul className="system-map__muted">{gaps.map(([count, label, files]) => (count ? (
          <li key={label}>{files?.length ? (
            <details className="system-map__gap">
              <summary>{label}: {number(count)}</summary>
              <Paged items={files} label={label}>
                {(file) => <span data-testid="missing-file"><RepositoryName label={labelOf(labels, file.repository)} />{" · "}<code>{file.path}</code></span>}
              </Paged>
            </details>
          ) : <>{label}: {number(count)}</>}</li>
        ) : null))}</ul>
      ) : null}
    </>
  );
}

/** The state of the whole change when there is no map to carry it. */
export function WholeChangeStatus({ overlay, labels }: { overlay?: MapImpact; labels: RepositoryLabels }) {
  const locale = useLocale();
  if (!overlay?.whole) return null;
  if (overlay.pending) return <p role="status">{text(locale, "Reading the impact…", "Auswirkung wird gelesen…")}</p>;
  return (
    <div className="code-map__note">
      <p role="status">{text(locale, "The impact of the whole change is unknown.", "Die Auswirkungen der gesamten Änderung sind unbekannt.")}</p>
      {overlay.unavailable ? null : <CoverageNote whole={overlay.whole} labels={labels} />}
    </div>
  );
}
