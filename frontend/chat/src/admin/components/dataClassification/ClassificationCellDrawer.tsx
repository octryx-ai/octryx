import { useEffect, useState } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { text as t, useLocale } from "../../../i18n/index";
import type { MatrixRow } from "./classificationMatrixRows";
import { cellDisplay, cellOptions, policiesForCell } from "./classificationMatrixRows";
import { loadGeneratedClassificationPolicies } from "../../../features/dataClassification/dataClassificationApi";

// The policies this cell generates, from the draft when there is one; null while they load.
function useCellPolicies(row: MatrixRow, levelKey: string, hasDraft: boolean) {
  const [policies, setPolicies] = useState<{ id: string; text: string }[] | null>(null);

  useEffect(() => {
    let cancelled = false;
    loadGeneratedClassificationPolicies(hasDraft ? "draft" : "published")
      .then((answer) => {
        const list = answer && typeof answer === "object" && Array.isArray((answer as { policies?: unknown }).policies)
          ? (answer as { policies: { id: string; text: string }[] }).policies : [];
        if (!cancelled) setPolicies(policiesForCell(list, levelKey, row));
      })
      .catch(() => { if (!cancelled) setPolicies([]); });
    return () => { cancelled = true; };
  }, [hasDraft, levelKey, row]);

  return policies;
}

// One cell of the matrix: its value (editable into the draft unless derived or read-only) and the policy it generates.
export function ClassificationCellDrawer({ row, levelKey, levelLabel, value, editable, hasDraft, onClose, onSave }: {
  row: MatrixRow;
  levelKey: string;
  levelLabel: string;
  value: unknown;
  editable: boolean;
  hasDraft: boolean;
  onClose: () => void;
  onSave: (value: unknown) => void;
}) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const options = cellOptions(row, value, locale);
  const [choice, setChoice] = useState(() => Math.max(0, options.findIndex((option) => option.value === value)));
  const policies = useCellPolicies(row, levelKey, hasDraft);

  const canEdit = editable && !row.derived;
  const footer = canEdit ? (
    <>
      <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
      <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="cell-save"
        disabled={options[choice]?.value === value} onClick={() => onSave(options[choice]?.value)}>
        {t(locale, "Add to draft", "In den Entwurf übernehmen")}
      </button>
    </>
  ) : <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Close", "Schliessen")}</button>;

  return (
    <SettingsDrawer eyebrow={t(locale, "Classification · Draft", "Klassifizierung · Entwurf")} title={`${row.label} · ${levelLabel}`} size="edit"
      onClose={onClose} footer={footer}>
      <div className="sk-page" data-testid="classification-cell-drawer">
        {row.derived ? (
          <p className="sk-hint">
            {t(locale, "Derived from each model's clearance: ", "Aus der Freigabe jedes Modells abgeleitet: ")}<b>{cellDisplay(row, value, locale).text}</b>
            {t(locale, ". Set it per model in ", ". Je Modell festlegen unter ")}
            <button type="button" className="sk-link" onClick={() => openAdminTab("modelCatalog")}>{t(locale, "Runtime → Model catalog", "Laufzeit → Modellkatalog")}</button>.
          </p>
        ) : (
          <label className="admin-panel__field">
            <span>{row.label}</span>
            <select value={String(choice)} disabled={!canEdit} data-testid="cell-value" onChange={(event) => setChoice(Number(event.target.value))}>
              {options.map((option, index) => <option key={option.text} value={String(index)}>{option.text}</option>)}
            </select>
          </label>
        )}
        {row.notEnforced ? <p className="sk-note">{t(locale, "Not enforced yet: the value is stored and shown, no job applies it today.",
          "Noch nicht durchgesetzt: Der Wert wird gespeichert und angezeigt, aber noch von keinem Job angewendet.")}</p> : null}
        {!editable ? <p className="sk-hint">{t(locale, "Read-only: platform admins change the classification policy.",
          "Schreibgeschützt: Plattform-Admins ändern die Klassifizierungsrichtlinie.")}</p> : null}
        <div className="work-detail__section">
          <h3>{t(locale, "Generated policy", "Erzeugte Richtlinie")}</h3>
          {policies === null ? <p className="sk-hint" role="status">{t(locale, "Loading…", "Wird geladen…")}</p>
            : policies.length ? <pre className="sk-code" data-testid="cell-policy">{policies.map((policy) => policy.text).join("\n\n")}</pre>
              : <p className="sk-hint">{t(locale, `No policy: this value does not restrict anything at ${levelLabel}.`,
                `Keine Richtlinie: Dieser Wert schränkt auf der Stufe ${levelLabel} nichts ein.`)}</p>}
        </div>
      </div>
    </SettingsDrawer>
  );
}
