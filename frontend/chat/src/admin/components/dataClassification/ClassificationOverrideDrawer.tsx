import { useState } from "react";

import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { text as t, useLocale } from "../../../i18n/index";
import type { MatrixRow } from "./classificationMatrixRows";
import { cellDisplay, cellValue } from "./classificationMatrixRows";
import { overrideOptions, overrideRows, overrideValue, setOverride } from "./classificationOverridesModel";
import type { Rules } from "../../../features/dataClassification/classificationPolicyModel";

// One rule: the level's value and the select for a stricter one.
function OverrideRow({ row, levelRules, draft, onChange }: {
  row: MatrixRow;
  levelRules: Rules | undefined;
  draft: Rules;
  onChange: (draft: Rules) => void;
}) {
  const locale = useLocale();
  const levelValue = cellValue(row, levelRules);
  const current = overrideValue(row, draft) ?? levelValue;
  const options = overrideOptions(row, levelValue, locale);
  const chosen = Math.max(0, options.findIndex((option) => option.value === current));
  return (
    <div className="sk-trow">
      <div className="sk-trow__txt">
        <div className="sk-name">{row.label}</div>
        <div className="sk-sub">{t(locale, "Level: ", "Stufe: ")}{cellDisplay(row, levelValue, locale).text}</div>
      </div>
      <select className="admin-users__toolbar-select" value={String(chosen)} data-testid={`override-${row.key}`}
        aria-label={row.label}
        onChange={(event) => onChange(setOverride(draft, row, options[Number(event.target.value)].value, levelValue))}>
        {options.map((option, index) => (
          <option key={option.text} value={String(index)} disabled={!option.allowed}>
            {option.text}{option.level ? t(locale, " (level)", " (Stufe)") : option.allowed ? ""
              : t(locale, " — looser, not allowed", " – lockerer, nicht erlaubt")}
          </option>
        ))}
      </select>
    </div>
  );
}

// A Workspace's classification: its level and the stricter-only overrides. Looser
// values are shown but cannot be picked; to loosen, change the rule for the whole level.
export function ClassificationOverrideDrawer({ name, levelLabel, levelRules, rows, overrides, busy, problem, onClose, onSave }: {
  name: string;
  levelLabel: string;
  levelRules: Rules | undefined;
  rows: MatrixRow[];
  overrides: Rules;
  busy: boolean;
  problem: string | null;
  onClose: () => void;
  onSave: (overrides: Rules) => void;
}) {
  const locale = useLocale();
  const [draft, setDraft] = useState<Rules>(overrides);
  const changed = JSON.stringify(draft) !== JSON.stringify(overrides);
  return (
    <SettingsDrawer eyebrow={t(locale, "Classification · Workspace", "Klassifizierung · Arbeitsbereich")} title={name} size="detail" onClose={onClose}
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="override-save"
            disabled={busy || !changed} onClick={() => onSave(draft)}>
            {t(locale, "Save", "Speichern")}
          </button>
        </>
      )}>
      <div className="sk-page" data-testid="classification-override-drawer">
        <div className="admin-panel__field"><span>{t(locale, "Level", "Stufe")}</span><b>{levelLabel}</b></div>
        <p className="sk-hint">{t(locale, "The level is set in the Workspace's own settings (Rules → Classification).",
          "Die Stufe wird in den Einstellungen des Arbeitsbereichs festgelegt (Regeln → Klassifizierung).")}</p>
        <div className="work-detail__section">
          <h3>{t(locale, "Stricter overrides", "Strengere Abweichungen")}</h3>
          {overrideRows(rows).map((row) => (
            <OverrideRow key={row.key} row={row} levelRules={levelRules} draft={draft} onChange={setDraft} />
          ))}
        </div>
        <p className="sk-note">{t(locale, "Looser values are not offered: an override can only restrict. To loosen, change the rule for the whole level.",
          "Lockerere Werte sind nicht wählbar: Eine Abweichung kann nur einschränken. Zum Lockern ändern Sie die Regel für die ganze Stufe.")}</p>
        {problem ? <p className="sk-err" role="alert">{problem}</p> : null}
      </div>
    </SettingsDrawer>
  );
}
