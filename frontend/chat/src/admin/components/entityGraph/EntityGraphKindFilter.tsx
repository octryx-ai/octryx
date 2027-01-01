// Advanced › Relationship kinds: hide relationships of a kind ("requires", "moved to", "removed" …) from the
// drawing. The entities stay; only the lines go. Offered when the view has more than one kind.
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import { humanizeRelation } from "./entityGraphDetailModel";

type Props = { kinds: [string, number][]; hidden: Set<string>; onToggle: (kind: string) => void };

export function EntityGraphKindFilter({ kinds, hidden, onToggle }: Props) {
  const locale = useLocale();
  if (kinds.length < 2) return null;
  return <div className="entity-graph__legend" role="group"
    aria-label={text(locale, "Relationship kinds: click to hide or show", "Beziehungsarten: Klick blendet aus oder ein")}>
    {kinds.map(([kind, count]) => <button key={kind} type="button" data-testid="kg-kind-chip" title={kind}
      className={`entity-graph__legend-item${hidden.has(kind) ? " entity-graph__legend-item--off" : ""}`}
      aria-pressed={!hidden.has(kind)} onClick={() => onToggle(kind)}>
      {humanizeRelation(kind, locale)} ({formatLocaleNumber(locale, count)})
    </button>)}
  </div>;
}
