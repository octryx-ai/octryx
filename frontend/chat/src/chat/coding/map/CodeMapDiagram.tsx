import { useId, useLayoutEffect, useMemo, useRef, useState, type KeyboardEvent } from "react";

import { text, useLocale } from "../../../i18n/index";
import { StatusLabel } from "../../../layout/StatusLabel";
import type { ImpactNode, ImpactPath, WorkspaceImpact } from "./api";
import { buildImpactMap, firstAffected, nextMapNode, nodeLabel, pathLevel, placeLabel, type ImpactMap } from "./codeMapModel";
import { reviewDependencies } from "../changes/reviewScope";
import { ArchitectureMap } from "./ArchitectureMap";
import { ReviewDependencies } from "./ReviewDependencies";
import { CodeMapChain } from "./CodeMapChain";
import { CodeMapGraphView } from "./CodeMapGraphView";
import { orderForGraph } from "./codeMapLayout";
import { distanceWord, levelTone, levelWord, typeWord } from "./codeMapWords";

type RepositoryName = (id: string) => string;

type MapView = "architecture" | "graph" | "list";

// The impact map, the shown view and the chosen item, which the arrow keys move.
function useImpactDiagram(impact: WorkspaceImpact, review?: boolean, changed?: ReadonlySet<string>) {
  const map = useMemo(() => buildImpactMap(impact), [impact]);
  const graphMap = useMemo(() => orderForGraph(map), [map]);
  const [view, setView] = useState<MapView>(review ? "architecture" : "graph");
  const [current, setCurrent] = useState(() => (changed && reviewDependencies(impact, changed)[0]?.id) ?? firstAffected(map));
  const buttons = useRef<Record<string, HTMLButtonElement | null>>({});
  const moveFocus = useRef(false);
  const helpId = useId();
  // The graph may only draw the next item after the choice moved, so focus follows the render.
  useLayoutEffect(() => {
    if (moveFocus.current && current) buttons.current[current]?.focus();
    moveFocus.current = false;
  }, [current]);
  const path = current ? map.paths[current] : null;

  function onKeyDown(event: KeyboardEvent) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const next = nextMapNode(view === "graph" ? graphMap : map, path?.node_id ?? "", event.key);
    if (!next) return;
    event.preventDefault();
    if (next === current) return;
    moveFocus.current = true;
    setCurrent(next);
  }

  const register = (id: string, element: HTMLButtonElement | null) => { buttons.current[id] = element; };
  return { map, graphMap, view, setView, current, setCurrent, path, helpId, onKeyDown, register };
}

export function CodeMapDiagram({ impact, repositoryName, onFollow, review, changed }: {
  review?: boolean; changed?: ReadonlySet<string>;
  impact: WorkspaceImpact; repositoryName: RepositoryName; onFollow: (node: ImpactNode) => void;
}) {
  const locale = useLocale();
  const { map, graphMap, view, setView, current, setCurrent, path, helpId, onKeyDown, register } = useImpactDiagram(impact, review, changed);
  if (!path || !current) return null;

  return (
    <section className="code-map__section" aria-label={text(locale, "Impact map", "Auswirkungskarte")}>
      <div className="code-map__section-head">
        <h3>{text(locale, "What is affected", "Was betroffen ist")}</h3>
        <span className="code-map__views" role="group" aria-label={text(locale, "View", "Ansicht")}>
          <ViewButton value="architecture" view={view} onView={setView} label={text(locale, "Architecture", "Architektur")} />
          <ViewButton value="graph" view={view} onView={setView} label={text(locale, "Graph", "Graph")} />
          <ViewButton value="list" view={view} onView={setView} label={text(locale, "List", "Liste")} />
        </span>
      </div>
      {view !== "architecture" ? <p id={helpId} className="code-map__muted">
        {view === "graph" ? text(locale, "One path per item. Select a file or symbol to trace its impact.",
          "Ein Pfad pro Eintrag. Datei oder Symbol auswählen, um die Auswirkungen zu verfolgen.") : text(locale, "Choose an item to see why it is affected. Arrow keys move along the chain.",
          "Wählen Sie ein Element, um zu sehen, warum es betroffen ist. Pfeiltasten folgen der Kette.")}
      </p> : null}
      {view === "architecture" ? (
        <>
          {changed ? <ReviewDependencies impact={impact} changed={changed} current={current}
            repositoryName={repositoryName} onSelect={setCurrent} /> : null}
          <ArchitectureMap changed={changed} impact={impact} repositoryName={repositoryName} current={current} onSelect={setCurrent} />
        </>
      ) : view === "graph" ? (
        <CodeMapGraphView map={graphMap} edges={impact.edges} path={path} originRepository={impact.repository_id} repositoryName={repositoryName}
          helpId={helpId} onSelect={setCurrent} onKeyDown={onKeyDown} register={register} />
      ) : (
        <ImpactLanes map={map} path={path} repositoryName={repositoryName}
          helpId={helpId} onSelect={setCurrent} onKeyDown={onKeyDown} register={register} />
      )}
      <CodeMapChain map={map} impact={impact} path={path} repositoryName={repositoryName} onFollow={onFollow} />
    </section>
  );
}

function ViewButton({ value, view, label, onView }: { value: MapView; view: MapView; label: string; onView: (view: MapView) => void }) {
  return <button type="button" className="code-map__button" aria-pressed={view === value} onClick={() => onView(value)}>{label}</button>;
}

/** The list view: one lane per distance. The item at the end of `path` is the chosen one. */
function ImpactLanes({ map, path, repositoryName, helpId, onSelect, onKeyDown, register }: {
  map: ImpactMap; path: ImpactPath; repositoryName: RepositoryName; helpId: string; onSelect: (id: string) => void;
  onKeyDown: (event: KeyboardEvent) => void; register: (id: string, element: HTMLButtonElement | null) => void;
}) {
  const locale = useLocale();
  return (
    <div className="code-map__lanes">
      <StartLane map={map} repositoryName={repositoryName} />
      {map.lanes.map((lane) => (
        <div key={lane.distance} className="code-map__lane" role="group" aria-label={distanceWord(locale, lane.distance)}
          aria-describedby={helpId} onKeyDown={onKeyDown}>
          <h4>{distanceWord(locale, lane.distance)}</h4>
          <ul>
            {lane.paths.map((item) => (
              <li key={item.node_id}>
                <MapNode item={item} node={map.nodes[item.node_id]} repositoryName={repositoryName}
                  selected={item.node_id === path.node_id} onChain={path.node_ids.includes(item.node_id)}
                  onSelect={() => onSelect(item.node_id)}
                  register={(element) => register(item.node_id, element)} />
              </li>
            ))}
          </ul>
        </div>
      ))}
    </div>
  );
}

function StartLane({ map, repositoryName }: { map: ImpactMap; repositoryName: RepositoryName }) {
  const locale = useLocale();
  const [first, ...declarations] = map.seeds;
  if (!first) return null;
  return (
    <div className="code-map__lane">
      <h4>{text(locale, "Start of the change", "Start der Änderung")}</h4>
      <div className="code-map__node code-map__node--start is-on-chain">
        <span className="code-map__muted">{typeWord(locale, first.node_type)} · {repositoryName(first.repository)}</span>
        <strong>{nodeLabel(first)}</strong>
        {nodeLabel(first) !== first.path || first.line_start ? <code>{placeLabel(first.path, first.line_start)}</code> : null}
      </div>
      {declarations.length ? (
        <details className="code-map__more">
          <summary>{text(locale, `Declarations in this file: ${declarations.length}`, `Deklarationen in dieser Datei: ${declarations.length}`)}</summary>
          <ul>{declarations.map((node) => <li key={node.id}><code>{nodeLabel(node)}</code></li>)}</ul>
        </details>
      ) : null}
    </div>
  );
}

function MapNode({ item, node, repositoryName, selected, onChain, onSelect, register }: {
  item: ImpactPath; node: ImpactNode; repositoryName: RepositoryName; selected: boolean; onChain: boolean;
  onSelect: () => void; register: (element: HTMLButtonElement | null) => void;
}) {
  const locale = useLocale();
  const level = pathLevel(item);
  return (
    <button type="button" ref={register} aria-pressed={selected} tabIndex={selected ? 0 : -1} onClick={onSelect}
      data-testid="code-map-node"
      className={`code-map__node${selected ? " is-selected" : ""}${onChain ? " is-on-chain" : ""}`}>
      <span className="code-map__muted">{typeWord(locale, node.node_type)} · {repositoryName(node.repository)}</span>
      <strong>{nodeLabel(node)}</strong>
      {nodeLabel(node) !== node.path || node.line_start ? <code>{placeLabel(node.path, node.line_start)}</code> : null}
      <StatusLabel label={levelWord(locale, level)} tone={levelTone(level)} />
    </button>
  );
}
