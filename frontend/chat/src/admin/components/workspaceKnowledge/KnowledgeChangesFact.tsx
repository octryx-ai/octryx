import { KnowledgeCitation } from "../../../features/workspaceKnowledge/KnowledgeCitation";
import { factSourceLink } from "../../../features/workspaceKnowledge/factSourceLink";
import type { ChangeFact } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { text, useLocale } from "../../../i18n/index";
import { compareFact } from "./changesModel";
import type { ChangeSide } from "./changesModel";
import { sideText } from "./changesText";

function Side({ label, side, after }: { label: string; side: ChangeSide; after?: boolean }) {
  const locale = useLocale();
  const named = "value" in side;
  return (
    <div className={`knowledge-changes__side${after ? " knowledge-changes__side--after" : ""}`}>
      <dt>{label}</dt>
      <dd className={named ? undefined : "knowledge-changes__note"}>{sideText(locale, side)}</dd>
    </div>
  );
}

/** One change: before and after where its type defines them, then the cited statement itself. */
export function KnowledgeChangesFact({ fact }: { fact: ChangeFact }) {
  const locale = useLocale();
  const comparison = compareFact(fact);
  const link = factSourceLink(fact, window.location.origin);
  return (
    <li className="knowledge-changes__fact">
      {comparison ? (
        <dl className="knowledge-changes__sides" data-testid="change-comparison">
          <Side label={text(locale, "Before", "Vorher")} side={comparison.before} />
          <Side label={text(locale, "After", "Nachher")} side={comparison.after} after />
        </dl>
      ) : null}
      <div>
        <span className="admin-panel__cell--muted">
          {fact.version || text(locale, "Version not stated", "Version nicht angegeben")} ·{" "}
        </span>
        {fact.fact}
      </div>
      <KnowledgeCitation title={fact.source_title} url={link?.href ?? null} captured={link?.captured}
        citation={fact.citation} section={fact.section} />
    </li>
  );
}
