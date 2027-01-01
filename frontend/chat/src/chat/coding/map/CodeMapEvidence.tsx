import { text, useLocale } from "../../../i18n/index";
import type { WorkspaceImpact } from "./api";
import { affectedByRepository, placeLabel, shortRevision } from "./codeMapModel";
import { contractWord, testReasonWord, warningWord } from "./codeMapWords";

type EvidenceProps = { impact: WorkspaceImpact; repositoryName: (id: string) => string };

export function AffectedFiles({ impact, repositoryName }: EvidenceProps) {
  const locale = useLocale();
  const groups = affectedByRepository(impact);
  if (!groups.length) return null;
  return (
    <section className="code-map__section" aria-label={text(locale, "Affected files", "Betroffene Dateien")}>
      <h3>{text(locale, "Affected files", "Betroffene Dateien")}</h3>
      {groups.map((group) => (
        <div key={group.id} className="code-map__group">
          <h4>{repositoryName(group.id)} <code title={group.files[0].revision}>{shortRevision(group.files[0].revision)}</code></h4>
          <ul className="code-map__list">{group.files.map((file) => <li key={file.path}><code>{file.path}</code></li>)}</ul>
        </div>
      ))}
    </section>
  );
}

export function LinkedTests({ impact, repositoryName }: EvidenceProps) {
  const locale = useLocale();
  return (
    <section className="code-map__section" aria-label={text(locale, "Tests to consider", "Relevante Tests")}>
      <h3>{text(locale, "Tests to consider", "Relevante Tests")}</h3>
      <p className="code-map__muted">{text(locale, "Suggested from the code, not measured test coverage.",
        "Aus dem Code abgeleitet, keine gemessene Testabdeckung.")}</p>
      {impact.test_candidates.length ? (
        <ul className="code-map__list" data-testid="code-map-tests">
          {impact.test_candidates.map((test) => (
            <li key={test.node_id}>
              <code>{placeLabel(test.path, test.line)}</code>{" "}
              <span className="code-map__muted">{repositoryName(test.repository)} · {testReasonWord(locale, test.reason)}</span>
            </li>
          ))}
        </ul>
      ) : <p>{text(locale, "The index links no test to this change.", "Der Index verknüpft keinen Test mit dieser Änderung.")}</p>}
    </section>
  );
}

/** What the result does not cover: limits, warnings and contracts that could not be verified. */
export function ResultGaps({ impact, repositoryName }: EvidenceProps) {
  const locale = useLocale();
  const { warnings, warning_count: total, contract_warnings: contracts, limits_reached: limits } = impact;
  const analyzed = impact.status === "ready" || impact.status === "partial" || impact.status === "truncated";
  const unjoined = analyzed && impact.contract_link_count === 0 && impact.coverage.repositories_indexed > 1;
  if (!warnings.length && !contracts.length && !limits.length && !unjoined) return null;
  return (
    <section className="code-map__section" aria-label={text(locale, "What may be missing", "Was fehlen kann")} data-testid="code-map-gaps">
      <h3>{text(locale, "What may be missing", "Was fehlen kann")}</h3>
      <ul className="code-map__list">
        {unjoined ? <li>{text(locale, "No verified contract connects the selected repositories. Effects on other repositories are unknown.",
          "Kein belegter Vertrag verbindet die gewählten Repositories. Auswirkungen auf andere Repositories sind unbekannt.")}</li> : null}
        {limits.map((code) => <li key={`limit:${code}`}>{warningWord(locale, code)}</li>)}
        {warnings.map((row, index) => (
          <li key={`warning:${index}`}><strong>{repositoryName(row.repository)}</strong>: {warningWord(locale, row.warning)}</li>
        ))}
        {contracts.map((row, index) => (
          <li key={`contract:${index}`}>
            <strong>{text(locale, "Contract not verified", "Vertrag nicht belegt")}</strong>
            {row.consumer && row.provider ? ` (${repositoryName(row.consumer)} → ${repositoryName(row.provider)})` : null}
            : {contractWord(locale, row.code)}
          </li>
        ))}
      </ul>
      {total > warnings.length ? <p className="code-map__muted">{text(locale, `${warnings.length} of ${total} warnings shown`,
        `${warnings.length} von ${total} Warnungen gezeigt`)}</p> : null}
    </section>
  );
}
