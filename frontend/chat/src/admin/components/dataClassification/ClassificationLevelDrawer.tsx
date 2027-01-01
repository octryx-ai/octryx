import { useMemo, useState } from "react";

import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { Checks, ToggleRow } from "../../../features/settingsKit/SettingsKit";
import { LEVEL_COLORS, levelColorClass } from "../../../features/settingsKit/levelColors";
import { text as t, useLocale, type Locale } from "../../../i18n/index";
import type { CatalogLevel } from "./classificationLevelCatalog";
import type { LevelRules, MatrixRow } from "./classificationMatrixRows";
import { cellDisplay, cellValue } from "./classificationMatrixRows";
import { levelKeyFrom, newLevelChecks, positionOptions, rankAfter, restrictingRows } from "./classificationLevelCatalog";

export type LevelDraft = { level: CatalogLevel; copyFrom: string | null };

const modelsTitle = (locale: Locale) => t(locale, "Models may process this level", "Modelle dürfen diese Stufe verarbeiten");
const modelsHint = (locale: Locale) => t(locale, "Off = no model, local or remote, may see content at this level.",
  "Aus = kein Modell, weder lokal noch extern, darf Inhalte dieser Stufe sehen.");

function Swatches({ value, onChange, disabled }: { value: string; onChange: (color: string) => void; disabled?: boolean }) {
  const locale = useLocale();
  return (
    <div className="sk-swatches" role="radiogroup" aria-label={t(locale, "Colour", "Farbe")}>
      {LEVEL_COLORS.map((color) => (
        <button key={color} type="button" role="radio" aria-checked={value === color} aria-label={color} disabled={disabled}
          className={`sk-swatch ${levelColorClass(color)}`} onClick={() => onChange(color)} />
      ))}
    </div>
  );
}

function AddLevelActions({ blocked, onClose, onAdd }: { blocked: boolean; onClose: () => void; onAdd: () => void }) {
  const locale = useLocale();
  return (
    <>
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="level-save"
        disabled={blocked} onClick={onAdd}>
        {t(locale, "Add to draft", "In den Entwurf übernehmen")}
      </button>
    </>
  );
}

function PositionField({ catalog, value, onChange }: { catalog: CatalogLevel[]; value: number; onChange: (position: number) => void }) {
  const locale = useLocale();
  return (
    <label className="admin-panel__field"><span>Position</span>
      <select value={String(value)} data-testid="level-position" onChange={(event) => onChange(Number(event.target.value))}>
        {positionOptions(catalog, locale).map((option) => <option key={option.index} value={String(option.index)}>{option.text}</option>)}
      </select>
    </label>
  );
}

function StartRulesField({ catalog, value, recommended, onChange }: {
  catalog: CatalogLevel[];
  value: string;
  recommended: string;
  onChange: (key: string) => void;
}) {
  const locale = useLocale();
  return (
    <label className="admin-panel__field"><span>{t(locale, "Start rules from", "Regeln übernehmen von")}</span>
      <select value={value} data-testid="level-copy" onChange={(event) => onChange(event.target.value)}>
        {catalog.map((level) => (
          <option key={level.key} value={level.key}>
            {level.label}{level.key === recommended ? t(locale, " (next stricter — recommended)", " (nächststrengere – empfohlen)") : ""}
          </option>
        ))}
      </select>
    </label>
  );
}

// The policies the new level would add, as text; "…" stands for a key not typed yet.
function GeneratedPolicies({ levelKey, rows, sourceRules, sourceLabel, modelsAllowed }: {
  levelKey: string;
  rows: MatrixRow[];
  sourceRules: LevelRules["rules"] | undefined;
  sourceLabel: string;
  modelsAllowed: boolean;
}) {
  const locale = useLocale();
  const key = levelKey || "…";
  return (
    <div className="work-detail__section">
      <h3>{t(locale, "Generated policies", "Erzeugte Richtlinien")}</h3>
      <pre className="sk-code" data-testid="level-generated">
        {rows.length
          ? rows.map((row) => `// ${row.label}: ${cellDisplay(row, cellValue(row, sourceRules), locale).text}\n@id("classification:${key}:${row.policySuffix}")\nforbid (principal, action, resource)\n  when { context.workspace.classification == "${key}" … };`).join("\n\n")
          : t(locale, `// No restricting rules (copied from ${sourceLabel})`, `// Keine einschränkenden Regeln (übernommen von ${sourceLabel})`)}
        {!modelsAllowed ? `\n\n@id("classification:${key}:no-models")\nforbid (principal, action == Action::"call_model", resource)\n  when { context.workspace.classification == "${key}" };` : ""}
      </pre>
    </div>
  );
}

// Add level: name, the immutable key it gives, the position between two
// levels (a free stored rank; existing ranks never move), colour, description, whether models may process it, and the
// level its rules start from (default: the next stricter level, so a new level never starts more permissive).
export function ClassificationAddLevelDrawer({ catalog, levels, rows, onClose, onSave }: {
  catalog: CatalogLevel[];
  levels: LevelRules[];
  rows: MatrixRow[];
  onClose: () => void;
  onSave: (draft: LevelDraft) => void;
}) {
  const locale = useLocale();
  const [name, setName] = useState("");
  const [position, setPosition] = useState(Math.max(0, catalog.length - 2));
  const [color, setColor] = useState("custom");
  const [description, setDescription] = useState("");
  const [modelsAllowed, setModelsAllowed] = useState(true);
  const stricter = (index: number) => (catalog[index + 1] ?? catalog[index])?.key ?? "";
  const [copyFrom, setCopyFrom] = useState(() => stricter(Math.max(0, catalog.length - 2)));

  const key = levelKeyFrom(name);
  const checks = newLevelChecks(catalog, key, name, position, locale);
  const rank = rankAfter(catalog, position);
  const sourceRules = levels.find((item) => item.level === copyFrom)?.rules;
  const generated = useMemo(() => restrictingRows(rows, sourceRules), [rows, sourceRules]);
  const sourceLabel = catalog.find((level) => level.key === copyFrom)?.label ?? copyFrom;

  return (
    <SettingsDrawer eyebrow={t(locale, "Classification · Draft", "Klassifizierung · Entwurf")} title={t(locale, "Add level", "Stufe hinzufügen")}
      size="detail" onClose={onClose}
      footer={(
        <AddLevelActions blocked={checks.some((check) => check.state === "bad") || rank === null} onClose={onClose}
          onAdd={() => onSave({
            level: { key, rank: rank ?? 0, label: name.trim(), color, description: description.trim(), models_allowed: modelsAllowed, builtin: false },
            copyFrom,
          })} />
      )}>
      <div className="sk-page" data-testid="classification-add-level">
        <div className="admin-panel__form-grid">
          <label className="admin-panel__field"><span>Name</span>
            <input value={name} data-testid="level-name" onChange={(event) => setName(event.target.value)} />
          </label>
          <label className="admin-panel__field"><span>{t(locale, "Key (cannot change later)", "Schlüssel (später nicht änderbar)")}</span>
            <input value={key} readOnly data-testid="level-key" />
          </label>
        </div>
        <PositionField catalog={catalog} value={position} onChange={(next) => { setPosition(next); setCopyFrom(stricter(next)); }} />
        <div className="admin-panel__field"><span>{t(locale, "Colour", "Farbe")}</span><Swatches value={color} onChange={setColor} /></div>
        <label className="admin-panel__field"><span>{t(locale, "Description (shown to everyone who picks a level)",
          "Beschreibung (für alle sichtbar, die eine Stufe wählen)")}</span>
          <textarea rows={2} value={description} data-testid="level-description" onChange={(event) => setDescription(event.target.value)} />
        </label>
        <ToggleRow title={modelsTitle(locale)} on={modelsAllowed} onChange={setModelsAllowed} testId="level-models" sub={modelsHint(locale)} />
        <StartRulesField catalog={catalog} value={copyFrom} recommended={stricter(position)} onChange={setCopyFrom} />
        <div className="work-detail__section"><h3>{t(locale, "Checks", "Prüfungen")}</h3><Checks items={checks} testId="level-checks" /></div>
        <GeneratedPolicies levelKey={key} rows={generated} sourceRules={sourceRules} sourceLabel={sourceLabel} modelsAllowed={modelsAllowed} />
      </div>
    </SettingsDrawer>
  );
}

// A level's own settings: name, colour, description, the model switch (built-ins keep theirs) and, for a custom
// level, retire (refused by the server while anything still uses the level).
export function ClassificationEditLevelDrawer({ level, editable, onClose, onSave, onRetire }: {
  level: CatalogLevel;
  editable: boolean;
  onClose: () => void;
  onSave: (level: CatalogLevel) => void;
  onRetire: () => void;
}) {
  const locale = useLocale();
  const [label, setLabel] = useState(level.label);
  const [color, setColor] = useState(level.color);
  const [description, setDescription] = useState(level.description);
  const [modelsAllowed, setModelsAllowed] = useState(level.models_allowed);
  const changed = label.trim() !== level.label || color !== level.color || description.trim() !== level.description
    || modelsAllowed !== level.models_allowed;
  return (
    <SettingsDrawer eyebrow={t(locale, `Classification · Level · rank ${level.rank}`, `Klassifizierung · Stufe · Rang ${level.rank}`)}
      title={level.label} size="edit" onClose={onClose}
      footer={editable ? (
        <>
          {!level.builtin ? (
            <button type="button" className="admin-panel__action-btn admin-panel__danger-btn" data-testid="level-retire" onClick={onRetire}>{t(locale, "Retire", "Stilllegen")}</button>
          ) : null}
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="level-edit-save"
            disabled={!changed || !label.trim()}
            onClick={() => onSave({ ...level, label: label.trim(), color, description: description.trim(), models_allowed: modelsAllowed })}>
            {t(locale, "Add to draft", "In den Entwurf übernehmen")}
          </button>
        </>
      ) : <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Close", "Schliessen")}</button>}>
      <div className="sk-page" data-testid="classification-edit-level">
        <label className="admin-panel__field"><span>Name</span>
          <input value={label} disabled={!editable} data-testid="level-edit-name" onChange={(event) => setLabel(event.target.value)} />
        </label>
        <div className="admin-panel__field"><span>{t(locale, "Key", "Schlüssel")}</span><span className="admin-policy-inline-code">{level.key}</span></div>
        <div className="admin-panel__field"><span>{t(locale, "Colour", "Farbe")}</span><Swatches value={color} onChange={setColor} disabled={!editable} /></div>
        <label className="admin-panel__field"><span>{t(locale, "Description", "Beschreibung")}</span>
          <textarea rows={2} value={description} disabled={!editable} onChange={(event) => setDescription(event.target.value)} />
        </label>
        <ToggleRow title={modelsTitle(locale)} on={modelsAllowed} disabled={!editable || level.builtin} onChange={setModelsAllowed}
          sub={level.builtin ? t(locale, "Fixed for a built-in level.", "Bei einer mitgelieferten Stufe fest vorgegeben.") : modelsHint(locale)} />
        {level.builtin ? <p className="sk-hint">{t(locale, "Built-in levels can be renamed and described, never retired.",
          "Mitgelieferte Stufen lassen sich umbenennen und beschreiben, aber nie stilllegen.")}</p> : null}
      </div>
    </SettingsDrawer>
  );
}
