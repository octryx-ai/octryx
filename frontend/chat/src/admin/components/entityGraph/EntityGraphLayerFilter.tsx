// Layer filter of the workspace graph: manual, configuration, operations (deterministic, cited)
// and extracted (Graphiti). The selection is read by the server, so counts describe what was loaded.
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import type { GraphLayer } from "./entityGraphTypes";
import { GRAPH_LAYERS, toggleGraphLayer } from "./entityGraphPresentation";

type Props = {
  selected: GraphLayer[];
  onChange: (layers: GraphLayer[]) => void;
  counts?: Partial<Record<GraphLayer, number>>;
};

export function EntityGraphLayerFilter({ selected, onChange, counts }: Props) {
  const locale = useLocale();
  return <div className="entity-graph__legend" role="group" aria-label={text(locale, "Filter by graph layer", "Nach Graph-Ebene filtern")}>
    {GRAPH_LAYERS.map((layer) => {
      const on = selected.includes(layer.id);
      const count = counts?.[layer.id];
      return <button key={layer.id} type="button" aria-pressed={on}
        className={`entity-graph__legend-item${on ? "" : " entity-graph__legend-item--off"}`}
        onClick={() => onChange(toggleGraphLayer(selected, layer.id))}>
        {text(locale, layer.label, layer.german)}{on && typeof count === "number" ? ` (${formatLocaleNumber(locale, count)})` : ""}
      </button>;
    })}
  </div>;
}
