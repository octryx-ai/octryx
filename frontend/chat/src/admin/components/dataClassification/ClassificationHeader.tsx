import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import "../../../features/settingsKit/settingsKit.css";
import type { ClassificationLevel } from "../../../features/dataClassification/dataClassificationTypes";
import { text as t, useLocale, type Locale } from "../../../i18n/index";

function engineModeText(mode: string | null, locale: Locale): { badge: string; label: string; sub: string } | null {
  if (mode === "off") {
    return { badge: "work-badge--neutral", label: t(locale, "Off", "Aus"),
      sub: t(locale, "Rules are enforced by the platform checks; Cedar is not consulted.",
        "Die Plattformprüfungen setzen die Regeln durch; Cedar wird nicht befragt.") };
  }
  if (mode === "shadow") {
    return { badge: "work-badge--running", label: t(locale, "Shadow", "Schattenmodus"),
      sub: t(locale, "Rules are enforced by the platform checks; Cedar compares.", "Die Plattformprüfungen setzen die Regeln durch; Cedar vergleicht.") };
  }
  if (mode === "enforce") {
    return { badge: "work-badge--active", label: t(locale, "Enforce", "Durchsetzen"),
      sub: t(locale, "Rules are enforced by the platform checks and by Cedar.", "Die Plattformprüfungen und Cedar setzen die Regeln durch.") };
  }
  return null;
}

type Props = {
  levels: ClassificationLevel[];
  defaultLevel: string | null;
  publishedDefault: string | null;
  unclassified: number | null;
  engineMode: string | null;
  editable: boolean;
  busy: boolean;
  onDefaultLevel: (level: string | null) => void;
  onApplyDefault: () => void;
};

// The header strip of Settings → Governance → Classification (the "Default data
// classification"): the level a new Workspace gets at creation (part of the governed draft), the Workspaces without a
// level with a one-off apply of the published level, and the policy engine mode.
export function ClassificationHeader({ levels, defaultLevel, publishedDefault, unclassified, engineMode, editable, busy,
  onDefaultLevel, onApplyDefault }: Props) {
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const engine = engineModeText(engineMode, locale);
  const publishedLabel = levels.find((level) => level.value === publishedDefault)?.label ?? null;
  const defaultTitle = t(locale, "Level for new Workspaces", "Stufe für neue Arbeitsbereiche");
  return (
    <div className="sk-headstrip" data-testid="classification-header">
      <div className="sk-kpi">
        <span className="sk-kpi__l">{defaultTitle}</span>
        <label className="admin-panel__field">
          <span className="sk-sr-only">{defaultTitle}</span>
          <select value={defaultLevel ?? ""} disabled={!editable || busy} data-testid="classification-default-level"
            onChange={(event) => onDefaultLevel(event.target.value || null)}>
            <option value="">{t(locale, "No level", "Keine Stufe")}</option>
            {levels.map((level) => <option key={level.value} value={level.value}>{level.label}</option>)}
          </select>
        </label>
        <span className="sk-sub">{t(locale, "Applied when a Workspace is created. Never used as a fallback at run time.",
          "Wird beim Anlegen eines Arbeitsbereichs gesetzt. Dient zur Laufzeit nie als Ersatzwert.")}</span>
      </div>
      <div className="sk-kpi">
        <span className="sk-kpi__l">{t(locale, "Workspaces without a level", "Arbeitsbereiche ohne Stufe")}</span>
        <span className="sk-kpi__v" data-testid="classification-unclassified">{unclassified ?? "–"}</span>
        <span className="sk-sub">
          {t(locale, "Without a level, seats and remote models are refused.", "Ohne Stufe werden Seats und externe Modelle abgelehnt.")}{" "}
          {editable && unclassified && publishedDefault ? (
            <button type="button" className="sk-link" disabled={busy} data-testid="classification-apply-default" onClick={onApplyDefault}>
              {t(locale, `Apply ${publishedLabel ?? "the default"}`, `${publishedLabel ?? "Standard"} anwenden`)}
            </button>
          ) : null}
        </span>
      </div>
      <div className="sk-kpi">
        <span className="sk-kpi__l">{t(locale, "Enforcement", "Durchsetzung")}</span>
        <span className="sk-kpi__v">
          {engine ? <span className={`work-badge ${engine.badge}`} data-testid="classification-engine-mode">{engine.label}</span> : "–"}
        </span>
        <span className="sk-sub">
          {engine ? engine.sub : t(locale, "The policy engine mode could not be read.", "Der Modus der Richtlinien-Engine konnte nicht gelesen werden.")}{" "}
          <button type="button" className="sk-link" onClick={() => openAdminTab("cedarPolicies")}>{t(locale, "Policies", "Richtlinien")}</button>
        </span>
      </div>
    </div>
  );
}
