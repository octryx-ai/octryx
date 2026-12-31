import { text, useLocale } from "../../../i18n/index";
import { contextLabel, crumbLabel, type GraphContext } from "./entityGraphFocusTrail";

// One step back as a plain button, and the focus trail as breadcrumbs: every earlier context (the whole view, a
// search, a neighbourhood) is one crumb; the last is where the reader is. Shown once there is a way back.
export function EntityGraphFocusBar({ current, trail, onBack }: {
  current: GraphContext; trail: GraphContext[]; onBack: (index: number) => void;
}) {
  const locale = useLocale();
  if (!trail.length) return null;
  const last = trail.length - 1;
  const backTo = (context: GraphContext) => text(locale, `Back to ${contextLabel(context)}`, `Zurück zu ${contextLabel(context, "de")}`);
  return <div className="kg-focus">
    <button type="button" className="admin-panel__action-btn kg-focus__back" title={backTo(trail[last])} aria-label={backTo(trail[last])}
      onClick={() => onBack(last)}><span aria-hidden="true">←</span> {text(locale, "Back", "Zurück")}</button>
    <nav className="kg-trail" aria-label={text(locale, "Graph focus trail", "Fokuspfad des Graphen")}>
      <ol>
        {trail.map((context, index) => <li key={index}>
          <button type="button" className="kg-trail__crumb" title={backTo(context)} onClick={() => onBack(index)}>
            {crumbLabel(context, locale)}</button>
          <span className="kg-trail__sep" aria-hidden="true">›</span>
        </li>)}
        <li><span className="kg-trail__current" aria-current="location">{crumbLabel(current, locale)}</span></li>
      </ol>
    </nav>
  </div>;
}
