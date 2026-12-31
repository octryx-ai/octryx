import { text, useLocale } from "../../i18n/index";
import type { ProjectOption } from "../../chatOptionTypes";
import { isNativeSource } from "./incident/workSourceModel";
import { DetailSection, FutureData, MappingGrid, ObjectList } from "./WorkItemDetailParts";
import { sourceStatusText, sourceTabText } from "./WorkItemDetailText";
import { FUTURE_SECTIONS, hasDetailValue, optionalSourceObject, sourceRaw } from "./workItemDetailValues";
import { WorkItemSource } from "./WorkItemSource";
import type { WorkItem } from "./workItemTypes";

const SECTIONS_DE: Record<string, string> = {
  execution_runs: "Ausführungen",
  validation_results: "Validierung und Richtlinienprüfungen",
};

/** The source's own fields; what was never captured is named in one line instead of an empty section each. */
export function WorkItemSourceTab({ item, projects, acceptanceCriteria }: {
  item: WorkItem; projects: ProjectOption[]; acceptanceCriteria: string;
}) {
  const locale = useLocale();
  const source = sourceTabText(locale, item.source_type);
  const linked = item.linked_issues || [];
  const sections = FUTURE_SECTIONS.map(({ key, title }) => ({
    key, title: text(locale, title, SECTIONS_DE[key] ?? title), value: optionalSourceObject(item, key),
  }));
  const missing = [
    ...(linked.length ? [] : [text(locale, "Linked issues", "Verknüpfte Vorgänge")]),
    ...sections.filter((section) => !hasDetailValue(section.value)).map((section) => section.title),
  ];
  return (
    <>
      <div className="work-detail__status-strip" data-testid="work-detail-source-status">
        <span>{sourceStatusText(locale, item)}</span>
      </div>
      <WorkItemSource item={item} projects={projects} acceptanceCriteria={acceptanceCriteria} part="fields" />
      {linked.length ? (
        <DetailSection title={text(locale, "Linked Issues", "Verknüpfte Vorgänge")}>
          <ObjectList values={linked} emptyText="" />
        </DetailSection>
      ) : null}
      {sections.filter((section) => hasDetailValue(section.value)).map((section) => (
        <DetailSection key={section.key} title={section.title}><FutureData value={section.value} /></DetailSection>
      ))}
      {missing.length ? (
        <p className="work-detail__empty" data-testid="work-source-missing">
          {text(locale, "Not captured yet", "Noch nicht erfasst")}: {missing.join(", ")}.
        </p>
      ) : null}
      {isNativeSource(item.source_type) ? null : <SourceMapping item={item} source={source} />}
    </>
  );
}

// The field ownership names internal fields (work_state, sync_state, pr_links): support detail, folded away with the raw
// evidence.
function SourceMapping({ item, source }: { item: WorkItem; source: string }) {
  const locale = useLocale();
  return (
    <DetailSection title={text(locale, "Source Mapping", "Quellzuordnung")}>
      <details className="work-detail__raw" data-testid="work-source-mapping-technical">
        <summary>{text(locale, "Technical details", "Technische Details")}</summary>
        <MappingGrid
          groups={[
            { title: text(locale, `${source}-owned`, `Führend: ${source}`),
              values: ["summary", "description", "status", "priority", "assignee", "fixVersion", "sprint"] },
            { title: text(locale, "Octryx-owned", "Führend: Octryx"),
              values: ["work_state", "sync_state", "change_plan", "execution_runs", "acceptance_state"] },
            { title: text(locale, "Sync-back candidates", "Kandidaten zum Zurückschreiben"),
              values: ["workflow_state", "comments", "pr_links", "validation_summary", "review_state"] },
          ]}
        />
        <h4>{text(locale, `Raw ${source} evidence`, `Rohdaten: ${source}`)}</h4>
        <pre>{JSON.stringify(sourceRaw(item) || {}, null, 2)}</pre>
      </details>
    </DetailSection>
  );
}
