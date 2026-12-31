import { useMemo, type CSSProperties, type KeyboardEvent } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import type { ImpactEdge, ImpactPath } from "./api";
import { graphLabel, shortPlace } from "./codeMapGraphLabels";
import { CodeMapGraphNode } from "./CodeMapGraphNode";
import { additionalLinks, buildImpactGraph, type GraphColumn, type GraphEdge, type ImpactGraph } from "./codeMapLayout";
import { stepLevel, nodeLabel, placeLabel, type ImpactMap } from "./codeMapModel";
import { distanceWord, levelWord, relationWord } from "./codeMapWords";
import "./codeMapGraph.css";

type CodeMapGraphViewProps = {
  /** Ordered with orderForGraph. */
  map: ImpactMap;
  edges: ImpactEdge[];
  path: ImpactPath;
  originRepository: string;
  repositoryName: (id: string) => string;
  helpId: string;
  onSelect: (id: string) => void;
  onKeyDown: (event: KeyboardEvent) => void;
  register: (id: string, element: HTMLButtonElement | null) => void;
};

const columnWord = (locale: Locale, distance: number) => (distance === 0
  ? text(locale, "Start of the change", "Start der Änderung") : distanceWord(locale, distance));

const edgeClass = (edge: GraphEdge) =>
  `code-map__edge${edge.level === "verified" ? "" : " is-unverified"}${edge.onChain ? " is-on-chain" : ""}`;

export function CodeMapGraphView({ map, edges, path, originRepository, repositoryName, helpId, onSelect, onKeyDown, register }: CodeMapGraphViewProps) {
  const locale = useLocale();
  const graph = useMemo(() => buildImpactGraph(map, path), [map, path]);
  const { links, counts } = useMemo(() => additionalLinks(map, edges), [map, edges]);
  const size = {
    "--graph-columns": graph.columns.length, "--graph-node": `${graph.nodeWidth}%`,
    "--graph-height": `${graph.height}px`, "--graph-compact-height": `${graph.compactHeight}px`,
  } as CSSProperties;

  return (
    <div className="code-map__graph">
      <GraphJump map={map} path={path} repositoryName={repositoryName} onSelect={onSelect} />
      <div className="code-map__graph-scroll">
        <div className="code-map__graph-frame" style={size}>
          <div className="code-map__graph-heads">
            {graph.columns.map((column) => <ColumnHead key={column.distance} column={column} onSelect={onSelect} />)}
          </div>
          <div className="code-map__graph-canvas" role="group" aria-describedby={helpId} onKeyDown={onKeyDown}
            aria-label={text(locale, "Dependency graph", "Abhängigkeitsgraph")}>
            <GraphEdges graph={graph} map={map} />
            {graph.nodes.map((place) => (
              <CodeMapGraphNode key={place.id} place={place} node={map.nodes[place.id]} item={map.paths[place.id]} path={path}
                originRepository={originRepository} repository={repositoryName(map.nodes[place.id].repository)}
                linkCount={counts.get(place.id)} onSelect={onSelect} register={register} />
            ))}
          </div>
        </div>
      </div>
      {links.length ? <AdditionalLinks links={links} map={map} repositoryName={repositoryName} onSelect={onSelect} /> : null}
      <p className="code-map__graph-legend code-map__muted">
        <span><i className="code-map__key" />{text(locale, "Verified in code", "Im Code belegt")}</span>
        <span><i className="code-map__key code-map__key--dashed" />{text(locale, "Other evidence", "Anderer Beleg")}</span>
        <span><i className="code-map__key code-map__key--repository" />{text(locale, "Another repository", "Anderes Repository")}</span>
      </p>
    </div>
  );
}

function GraphJump({ map, path, repositoryName, onSelect }: Pick<CodeMapGraphViewProps, "map" | "path" | "repositoryName" | "onSelect">) {
  const locale = useLocale();
  return (
    <label className="code-map__graph-jump">
      <span className="code-map__muted">{text(locale, "Go to", "Gehe zu")}</span>
      <select className="code-map__input" value={path.node_id} onChange={(event) => onSelect(event.target.value)}>
        {map.lanes.map((lane) => (
          <optgroup key={lane.distance} label={`${distanceWord(locale, lane.distance)} (${lane.paths.length})`}>
            {lane.paths.map(({ node_id: id }) => (
              <option key={id} value={id}>{[graphLabel(map.nodes[id]), repositoryName(map.nodes[id].repository), shortPlace(map.nodes[id])].filter(Boolean).join(" · ")}</option>
            ))}
          </optgroup>
        ))}
      </select>
    </label>
  );
}

function GraphEdges({ graph, map }: { graph: ImpactGraph; map: ImpactMap }) {
  const locale = useLocale();
  const edgeTitle = (edge: GraphEdge) =>
    `${nodeLabel(map.nodes[edge.to])} ${relationWord(locale, edge.relation)} ${nodeLabel(map.nodes[edge.from])} · ${levelWord(locale, edge.level)}`;
  return (
    <>
      <svg className="code-map__edges code-map__edges--wide" viewBox={`0 0 100 ${graph.height}`} preserveAspectRatio="none" aria-hidden="true">
        {graph.edges.map((edge) => <path key={edge.id} d={edge.wide} className={edgeClass(edge)}><title>{edgeTitle(edge)}</title></path>)}
      </svg>
      <svg className="code-map__edges code-map__edges--compact" aria-hidden="true">
        {graph.edges.map((edge) => <path key={edge.id} d={edge.compact} className={edgeClass(edge)}><title>{edgeTitle(edge)}</title></path>)}
      </svg>
    </>
  );
}

function AdditionalLinks({ links, map, repositoryName, onSelect }: Pick<CodeMapGraphViewProps, "map" | "repositoryName" | "onSelect"> & {
  links: ImpactEdge[];
}) {
  const locale = useLocale();
  const endpoint = (id: string) => {
    const node = map.nodes[id];
    const label = [repositoryName(node.repository), graphLabel(node), placeLabel(node.path, node.line_start)].join(" · ");
    return map.paths[id] ? <button type="button" className="code-map__button" onClick={() => onSelect(id)}>{label}</button> : label;
  };
  return (
    <details className="code-map__more">
      <summary>{text(locale, `Additional links (${links.length})`, `Weitere Verbindungen (${links.length})`)}</summary>
      <ul className="code-map__extra-links">
        {links.map((edge) => (
          <li key={edge.id}>
            {endpoint(edge.source_node_id)}
            <span>{relationWord(locale, edge.relation)} · {levelWord(locale, stepLevel(edge.relation, edge.confidence))}</span>
            {endpoint(edge.target_node_id)}
          </li>
        ))}
      </ul>
    </details>
  );
}

function ColumnHead({ column, onSelect }: { column: GraphColumn; onSelect: (id: string) => void }) {
  const locale = useLocale();
  const { distance, shown, total, from, previous, next } = column;
  const label = columnWord(locale, distance);
  // aria-disabled keeps the keyboard focus on the button at either end.
  const pager = (target: string | null, name: string, sign: string) => (
    <button type="button" className="code-map__graph-page" aria-label={`${name}: ${label}`} aria-disabled={!target}
      onClick={() => { if (target) onSelect(target); }}>{sign}</button>
  );
  return (
    <div className="code-map__graph-head">
      <h4>{label}</h4>
      {shown.length < total ? (
        <div className="code-map__graph-pager">
          {pager(previous, text(locale, "Previous", "Zurück"), "‹")}
          <span className="code-map__muted">{shown.length ? `${from + 1}–${from + shown.length}` : "0"} / {total}</span>
          {pager(next, text(locale, "Next", "Weiter"), "›")}
        </div>
      ) : null}
    </div>
  );
}
