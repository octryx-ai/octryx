import type { ReactNode } from "react";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { ChangeInsight } from "./api";
import { insightFacts, insightWord, isHistoryGap } from "./changeInsightWords";
import { ChangeReasons } from "./ChangeReasons";
import { shortRevision } from "./codeMapModel";
import { sourceKey } from "./insightSource";
import { InsightSourceLink } from "./InsightSourceLink";
import { RepositoryName } from "./RepositoryName";
import { labelOf, type RepositoryLabels } from "./repositoryNames";
import { Paged } from "./SystemMapDetails";

/** Leads next to the graph result. They never add to the marks or to the number of analyzed files. */
export function ChangeInsights({ insights, unavailable = false, workspaceId, labels, open }: {
  insights: ChangeInsight[];
  /** The service could not read all leads, so missing ones mean unknown and not "none". */
  unavailable?: boolean;
  workspaceId: string; labels: RepositoryLabels; open: boolean;
}) {
  const locale = useLocale();
  const gaps = insights.filter(isHistoryGap);
  const checks = insights.filter((item) => item.kind === "check");
  const leads = insights.filter((item) => item.kind !== "check" && !isHistoryGap(item))
    .sort((a, b) => priority(a) - priority(b));
  const number = (value: number) => formatLocaleNumber(locale, value);
  const row = (item: ChangeInsight) => <InsightRow insight={item} workspaceId={workspaceId} labels={labels} />;
  const leadsTitle = text(locale, "History and rules", "Historie und Regeln");
  const checksTitle = text(locale, "Suggested checks", "Vorgeschlagene Prüfungen");
  const gapsTitle = text(locale, "History is incomplete", "Historie ist unvollständig");
  return (
    <>
      {unavailable ? (
        <p className="code-map__note code-map__note--problem" role="status" data-testid="change-insights-unavailable">
          {text(locale, "History and suggested checks could not be fully loaded. The impact from the code graph is not affected.",
            "Historie und vorgeschlagene Prüfungen konnten nicht vollständig geladen werden. Die Auswirkungen aus dem Codegraphen sind davon nicht betroffen.")}
        </p>
      ) : null}
      <ChangeReasons insights={insights} workspaceId={workspaceId} labels={labels} />
      {insights.length ? (
        <details className="code-map__more code-map__insights" data-testid="change-insights" open={open}>
          <summary>{[
            leads.length ? `${leadsTitle}: ${number(leads.length)}` : null,
            checks.length ? `${checksTitle}: ${number(checks.length)}` : null,
            gaps.length ? gapsTitle : null,
          ].filter(Boolean).join(" · ")}</summary>
          <div className="code-map__insight-groups">
            <InsightGroup title={leadsTitle} items={leads} testId="change-leads" row={row}
              hint={text(locale, "Leads only. They are not results of the code graph and do not count as analyzed files.",
                "Nur Hinweise. Sie sind keine Ergebnisse des Codegraphen und zählen nicht als analysierte Dateien.")} />
            <InsightGroup title={checksTitle} items={checks} testId="change-checks" row={row}
              hint={text(locale, "Ideas for what to verify. These are not test files that were found, and nothing was run.",
                "Vorschläge, was zu prüfen ist. Das sind keine gefundenen Testdateien, und es wurde nichts ausgeführt.")} />
            <InsightGroup title={gapsTitle} items={gaps} testId="change-history-gaps" row={row}
              hint={text(locale, "Missing history does not mean that nothing changed. Each entry names one example.",
                "Fehlende Historie bedeutet nicht, dass sich nichts geändert hat. Jeder Eintrag nennt ein Beispiel.")} />
          </div>
        </details>
      ) : null}
    </>
  );
}

/** One kind of insight with what it does and does not mean; nothing when there is none of it. */
function InsightGroup({ title, hint, items, testId, row }: {
  title: string; hint: string; items: ChangeInsight[]; testId: string; row: (item: ChangeInsight) => ReactNode;
}) {
  if (!items.length) return null;
  return (
    <section aria-label={title} data-testid={testId}>
      <h4>{title}</h4>
      <p className="code-map__muted">{hint}</p>
      <Paged items={items} label={title}>{row}</Paged>
    </section>
  );
}

function priority(item: ChangeInsight): number {
  if (item.kind === "protected") return 0;
  if (item.kind === "decision" || sourceKey(item)) return 1;
  if (item.kind === "revision_link") return 2;
  return 3;
}

function InsightRow({ insight, workspaceId, labels }: { insight: ChangeInsight; workspaceId: string; labels: RepositoryLabels }) {
  const locale = useLocale();
  const { repository, path, revision, related_repository: relatedRepository, related_path: relatedPath } = insight;
  return (
    <div className="code-map__insight" data-testid="change-insight">
      <strong>{insightWord(locale, insight)}</strong>
      <span>
        <RepositoryName label={labelOf(labels, repository)} />{" · "}<code>{path}</code>{" · "}<code title={revision}>{shortRevision(revision)}</code>
      </span>
      {relatedPath || relatedRepository ? (
        <span>
          {text(locale, "Related:", "Zugehörig:")}{" "}
          {relatedRepository ? <RepositoryName label={labelOf(labels, relatedRepository)} /> : null}
          {relatedRepository && relatedPath ? " · " : null}
          {relatedPath ? <code>{relatedPath}</code> : null}
        </span>
      ) : null}
      <InsightSourceLink insight={insight} workspaceId={workspaceId} />
      {insightFacts(locale, insight).map(({ label, value }) => <span key={label} className="code-map__muted">{label}: {value}</span>)}
    </div>
  );
}
