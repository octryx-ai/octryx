import { text as t, useLocale } from "../../../i18n/index";
import type { TestReport } from "../../../features/policyEngine/policyEngineVersions";
import { usePolicyLabel } from "./policyNames";

// The saved test cases' result for one policy text: a failing case blocks publishing.
export function PolicyTestReport({ report }: { report: TestReport }) {
  const locale = useLocale();
  const label = usePolicyLabel();
  if (!report.total) {
    return (
      <p className="admin-panel__hint" data-testid="policy-tests-none">
        {t(locale, "No saved test cases yet (Test bench tab).", "Noch keine gespeicherten Testfälle (Tab „Prüfstand“).")}
      </p>
    );
  }
  return (
    <div className={report.ok ? "admin-panel__success" : "workspace-classification__message"} role={report.ok ? "status" : "alert"} data-testid="policy-tests-report">
      <p>{report.ok
        ? t(locale, `All ${report.total} saved test cases pass.`, `Alle ${report.total} gespeicherten Testfälle sind bestanden.`)
        : t(locale, `${report.failed} of ${report.total} saved test cases fail: publishing is blocked.`,
          `${report.failed} von ${report.total} gespeicherten Testfällen schlagen fehl: Veröffentlichen ist gesperrt.`)}</p>
      {report.failed ? (
        <ul>
          {report.results.filter((item) => !item.passed).map((item) => {
            const policies = item.determining.map(label).join(", ");
            return (
              <li key={item.id} data-testid="policy-tests-failure">
                {item.name}{t(locale, ": expected ", ": erwartet ")}{item.expected}{t(locale, ", got ", ", erhalten ")}{item.actual}
                {policies ? t(locale, ` (by ${policies})`, ` (durch ${policies})`) : ""}
              </li>
            );
          })}
        </ul>
      ) : null}
    </div>
  );
}
