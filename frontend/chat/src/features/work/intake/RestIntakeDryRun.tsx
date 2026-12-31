import { useEffect, useState } from "react";

import type { IntakeDiscovery, IntakeDraft } from "./workIntakeDraft";
import { refusalOf } from "./restIntakeRefusals";
import { sampleView, type SampleView } from "./restIntakeSample";
import { sampleWords, useRestIntakeText } from "./restIntakeText";
import { sampleIntake } from "./workIntakeSetupApi";

type Sample = { answer: Record<string, unknown>; states: Array<{ key: string; label: string }> };

// The dry run of a Custom REST Work source: one page, read as the chosen role and mapped. The answer is kept as sent, so
// the shown result follows the language without another request.
export function RestDryRun({ draft, found, workspaceId }: { draft: IntakeDraft; found: IntakeDiscovery | null; workspaceId: string }) {
  const { locale, t, say } = useRestIntakeText();
  const [sample, setSample] = useState<Sample | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const key = JSON.stringify([draft.connection_id, draft.rest]);
  useEffect(() => { setSample(null); setError(null); }, [key]);

  async function run() {
    setBusy(true);
    setError(null);
    try {
      setSample({ answer: await sampleIntake(workspaceId, draft), states: found?.work_states ?? [] });
    } catch (failure) {
      setSample(null);
      setError(refusalOf(failure).text);
    } finally {
      setBusy(false);
    }
  }

  const title = t("Dry run", "Probelauf");
  return (
    <section className="work-intake__section" aria-label={title} data-testid="rest-intake-dry-run">
      <div className="admin-panel__section-header work-intake__subhead">
        <span>{title}</span>
        <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => void run()}>
          {busy ? t("Reading…", "Wird gelesen…") : t("Run dry run", "Probelauf starten")}
        </button>
      </div>
      <p className="work-intake__muted">{t("Reads one page as the chosen role and maps it. Creates nothing and stores nothing; the call is audited.",
        "Liest eine Seite mit der gewählten Rolle und ordnet sie zu. Erstellt und speichert nichts; der Aufruf wird protokolliert.")}</p>
      {error ? <p className="rst-field__error" role="alert">{say(error)}</p> : null}
      {sample ? <DryRunResult view={sampleView(sample.answer, sample.states, sampleWords(locale))} /> : null}
    </section>
  );
}

function DryRunResult({ view }: { view: SampleView }) {
  const { t } = useRestIntakeText();
  const closed = view.closed === 1
    ? t("1 record is in a closed status and would close its Work item.",
      "1 Datensatz hat einen abgeschlossenen Status und würde seinen Vorgang schliessen.")
    : t(`${view.closed} records are in a closed status and would close its Work item.`,
      `${view.closed} Datensätze haben einen abgeschlossenen Status und würden ihre Vorgänge schliessen.`);
  return (
    <>
      <div className="work-intake__kv" data-testid="rest-intake-dry-run-facts">
        <div><b>{t("Read", "Gelesen")}</b>{view.read}{view.lastPage ? "" : t(" (first page)", " (erste Seite)")}</div>
        <div><b>{t("Would map", "Würde zuordnen")}</b>{view.mapped}</div>
        <div><b>{t("Dropped", "Verworfen")}</b>{view.dropped}{view.droppedReasons.length ? <span className="work-intake__muted">{view.droppedReasons.join(" · ")}</span> : null}</div>
        <div><b>{t("Read as", "Gelesen als")}</b>{view.role || "–"}</div>
      </div>
      {view.rows.length ? <DryRunTable rows={view.rows} />
        : <p className="admin-panel__hint">{t("No record of this page could be mapped.", "Kein Datensatz dieser Seite konnte zugeordnet werden.")}</p>}
      {view.closed ? <p className="work-intake__muted">{closed}</p> : null}
    </>
  );
}

function DryRunTable({ rows }: { rows: SampleView["rows"] }) {
  const { t } = useRestIntakeText();
  const heads = { key: t("Key", "Schlüssel"), title: t("Title", "Titel"), status: "Status", becomes: t("Becomes", "Wird zu"),
    extra: t("Mapped fields", "Zugeordnete Felder") };
  return (
    <table className="admin-panel__table work-cards">
      <thead><tr><th>{heads.key}</th><th>{heads.title}</th><th>{heads.status}</th><th>{heads.becomes}</th><th>{heads.extra}</th></tr></thead>
      <tbody>
        {rows.map((row) => (
          <tr key={row.key}>
            <td data-label={heads.key} className="work-mono">{row.key}</td>
            <td data-label={heads.title}>{row.title}</td>
            <td data-label={heads.status}>{row.status || "–"}</td>
            <td data-label={heads.becomes}>{row.becomes}</td>
            <td data-label={heads.extra}>{row.extra || "–"}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}
