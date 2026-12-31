import type { ReactNode } from "react";

import { text as t, useLocale } from "../../../i18n/index";
import type { TestReport } from "../../../features/policyEngine/policyEngineVersions";

// Step 6 "Check & save": whether the generated policy validates, what it would block (examples,
// added by the caller), and the saved test cases that run on every save and again at publish.
export function BuilderCheckPane({ valid, schemaVersion, report, examples, traffic }: {
  valid: boolean;
  schemaVersion: string;
  report: TestReport | null;
  examples?: ReactNode;
  /** What the saved policy would block in live traffic (draft shadow). */
  traffic?: ReactNode;
}) {
  const locale = useLocale();
  return (
    <section className="admin-panel__card policies__pane" data-testid="builder-pane-check">
      <div className="admin-panel__section-header"><span>{t(locale, "Check & save", "Prüfen und speichern")}</span>
        <span className={`work-badge ${valid ? "work-badge--active" : "work-badge--attention"}`} data-testid="builder-check-valid">{valid ? t(locale, "Valid", "Gültig") : t(locale, "Not valid yet", "Noch nicht gültig")}</span></div>
      <p className="admin-panel__hint">
        {valid ? t(locale, `The generated Cedar validates against schema ${schemaVersion} and is a forbid with a unique @id.`,
          `Der generierte Cedar-Code entspricht dem Schema ${schemaVersion} und ist ein forbid mit eindeutiger @id.`)
          : t(locale, "Complete the steps marked on the right; the server checks the generated Cedar while you edit.",
            "Vervollständigen Sie die rechts markierten Schritte; der Server prüft den generierten Cedar-Code während der Bearbeitung.")}
      </p>
      {examples ?? (
        <div className="admin-panel__section-header"><span>{t(locale, "Saved test cases", "Gespeicherte Testfälle")}</span>
          {report && report.total ? <span className={`work-badge ${report.ok ? "work-badge--active" : "work-badge--danger"}`} data-testid="builder-check-cases">{report.passed} / {report.total} {t(locale, "pass", "bestanden")}</span>
            : <span className="work-badge work-badge--neutral" data-testid="builder-check-cases">{t(locale, "None saved", "Keine gespeichert")}</span>}</div>
      )}
      <p className="admin-panel__hint">{t(locale, "Saved cases run on every draft save and again at publish; a failing case blocks publishing.",
        "Gespeicherte Fälle laufen bei jedem Speichern des Entwurfs und erneut beim Veröffentlichen; ein fehlgeschlagener Fall verhindert das Veröffentlichen.")}</p>
      {traffic ? (
        <>
          <div className="admin-panel__section-header"><span>{t(locale, "Real traffic (last 24 h)", "Echter Datenverkehr (letzte 24 Std.)")}</span><span className="work-badge work-badge--neutral">{t(locale, "Draft shadow", "Entwurf im Beobachtungsmodus")}</span></div>
          {traffic}
        </>
      ) : null}
    </section>
  );
}
