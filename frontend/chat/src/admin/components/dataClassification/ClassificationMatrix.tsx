import { Fragment, useState } from "react";

import { levelColorClass } from "../../../features/settingsKit/levelColors";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import type { LevelRules, MatrixRow } from "./classificationMatrixRows";
import { cellDisplay, cellValue } from "./classificationMatrixRows";
import "./classification-matrix.css";

export type MatrixLevel = { key: string; label: string; description: string; color: string | null; draft?: boolean };

// The levels × rules matrix: levels as columns, rules as rows grouped by family; a cell shows
// its value as a short phrase and opens the cell drawer. Cells that differ from the published policy are marked.
// On a phone each rule is a card and every cell names its level (classification-matrix.css).
// A row added from the effect catalog: its cells come from the rule's threshold.
export type ExtraRow = { key: string; label: string; draft: boolean; cell: (level: string) => { text: string; tone: string }; onClick: () => void };

const rulesOf = (source: LevelRules[], level: string) => source.find((item) => item.level === level)?.rules;
const draftText = (locale: Locale) => t(locale, "Draft", "Entwurf");

/** A cell's value now and, when it differs, the published one ("" for a level that is not published yet). */
function readCell(row: MatrixRow, level: string, rules: LevelRules[], published: LevelRules[], locale: Locale) {
  const value = cellValue(row, rulesOf(rules, level));
  const before = rulesOf(published, level);
  const old = cellValue(row, before);
  const changed = JSON.stringify(value) !== JSON.stringify(old);
  return { shown: cellDisplay(row, value, locale), changed, was: changed && before ? cellDisplay(row, old, locale).text : "" };
}

function MatrixHead({ levels, onLevel }: { levels: MatrixLevel[]; onLevel?: (level: string) => void }) {
  const locale = useLocale();
  return (
    <thead>
      <tr>
        <th scope="col">{t(locale, "Rule", "Regel")}</th>
        {levels.map((level) => (
          <th key={level.key} scope="col" className={level.draft ? "is-draft" : ""} title={level.description}>
            <button type="button" className="sk-cell-btn sk-lv" data-testid={`matrix-level-${level.key}`} disabled={!onLevel}
              onClick={() => onLevel?.(level.key)}>
              <span className={`sk-dot ${levelColorClass(level.color)}`} aria-hidden="true" />
              {level.label}
              {level.draft ? <span className="work-badge work-badge--attention">{draftText(locale)}</span> : null}
            </button>
            {level.description ? <small>{level.description}</small> : null}
          </th>
        ))}
      </tr>
    </thead>
  );
}

function FamilyRow({ levels, title }: { levels: MatrixLevel[]; title: string }) {
  return <tr className="sk-fam"><th colSpan={levels.length + 1} scope="colgroup">{title}</th></tr>;
}

function RuleRow({ row, levels, rules, published, onCell }: {
  row: MatrixRow;
  levels: MatrixLevel[];
  rules: LevelRules[];
  published: LevelRules[];
  onCell: (level: string, row: MatrixRow) => void;
}) {
  const locale = useLocale();
  return (
    <tr data-testid={`matrix-row-${row.key}`}>
      <th scope="row">
        {row.label}
        {row.notEnforced ? <> <span className="work-badge work-badge--neutral">{t(locale, "Not enforced yet", "Noch nicht durchgesetzt")}</span></> : null}
        {row.derived ? <> <span className="work-badge work-badge--neutral">{t(locale, "From Model catalog", "Aus dem Modellkatalog")}</span></> : null}
        {row.sub ? <small>{row.sub}</small> : null}
      </th>
      {levels.map((level) => {
        const { shown, changed, was } = readCell(row, level.key, rules, published, locale);
        const policyId = `classification:${level.key}:${row.policySuffix}`;
        return (
          <td key={level.key} data-label={level.label} className={changed || level.draft ? "is-draft" : ""}>
            <button type="button" className={`sk-cell-btn sk-cell ${shown.tone ? `sk-cell--${shown.tone}` : ""}`}
              data-testid={`matrix-cell-${row.key}-${level.key}`}
              title={row.derived ? t(locale, "Set per model in Runtime → Model catalog", "Je Modell festgelegt unter Laufzeit → Modellkatalog")
                : t(locale, `Generated: ${policyId}`, `Erzeugt: ${policyId}`)}
              onClick={() => onCell(level.key, row)}>
              {shown.text}
            </button>
            {was ? <small className="matrix-was">{t(locale, "was ", "vorher ")}{was}</small> : null}
          </td>
        );
      })}
    </tr>
  );
}

function AddedRuleRow({ row, levels }: { row: ExtraRow; levels: MatrixLevel[] }) {
  const locale = useLocale();
  return (
    <tr data-testid={`matrix-row-${row.key}`}>
      <th scope="row">
        {row.label}
        {row.draft ? <> <span className="work-badge work-badge--attention">{draftText(locale)}</span></> : null}
      </th>
      {levels.map((level) => {
        const shown = row.cell(level.key);
        return (
          <td key={level.key} data-label={level.label} className={row.draft ? "is-draft" : ""}>
            <button type="button" className={`sk-cell-btn sk-cell ${shown.tone ? `sk-cell--${shown.tone}` : ""}`} onClick={row.onClick}>
              {shown.text}
            </button>
          </td>
        );
      })}
    </tr>
  );
}

export function ClassificationMatrix({ levels, rows, rules, published, onCell, onLevel, extraRows = [] }: {
  levels: MatrixLevel[];
  rows: MatrixRow[];
  rules: LevelRules[];
  published: LevelRules[];
  onCell: (level: string, row: MatrixRow) => void;
  onLevel?: (level: string) => void;
  extraRows?: ExtraRow[];
}) {
  const locale = useLocale();
  const [changedOnly, setChangedOnly] = useState(false);
  const changedRows = rows.filter((row) => levels.some((level) => readCell(row, level.key, rules, published, locale).changed));
  const changedExtra = extraRows.filter((row) => row.draft);
  const changes = changedRows.length + changedExtra.length;
  const total = rows.length + extraRows.length;
  const filtered = changedOnly && changes > 0;
  const shownRows = filtered ? changedRows : rows;
  const shownExtra = filtered ? changedExtra : extraRows;
  let family = "";
  return (
    <>
      {changes ? (
        <div className="sk-row">
          <label className="admin-panel__checkbox">
            <input type="checkbox" checked={changedOnly} data-testid="matrix-changed-only" onChange={(event) => setChangedOnly(event.target.checked)} />
            {t(locale, "Changed only", "Nur geänderte")}
          </label>
          <span className="sk-muted" role="status">{t(locale, `${changes} of ${total} rules differ from the published policy`,
            `${changes} von ${total} Regeln weichen von der veröffentlichten Richtlinie ab`)}</span>
        </div>
      ) : null}
      <div className="sk-matrix-wrap">
        <table className="sk-matrix classification-matrix" data-testid="classification-matrix">
          <MatrixHead levels={levels} onLevel={onLevel} />
          <tbody>
            {shownRows.map((row) => {
              const header = row.family !== family ? (family = row.family) : null;
              return (
                <Fragment key={row.key}>
                  {header ? <FamilyRow levels={levels} title={header} /> : null}
                  <RuleRow row={row} levels={levels} rules={rules} published={published} onCell={onCell} />
                </Fragment>
              );
            })}
            {shownExtra.length ? <FamilyRow levels={levels} title={t(locale, "Added rules", "Hinzugefügte Regeln")} /> : null}
            {shownExtra.map((row) => <AddedRuleRow key={row.key} row={row} levels={levels} />)}
          </tbody>
        </table>
      </div>
    </>
  );
}
