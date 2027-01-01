import { useId, useMemo, useState, type CSSProperties } from "react";
import { text, useLocale } from "../../../i18n/index";
import { ArchitectureViewport } from "./ArchitectureViewport";
import { repositoryLabels, type RepositoryLabels } from "./repositoryNames";
import { Legend, SceneView } from "./SystemMapCanvas";
import { Details, Paged, PlaceButton } from "./SystemMapDetails";
import { ImpactSummary, type MapNotice } from "./SystemMapMarkers";
import { MapPosition, MapSearch } from "./SystemMapNavigation";
import { buildImpactView, type ImpactView, type MapImpact, type MarkKind } from "./systemMapImpact";
import { CARD_FOOT, CARD_HEAD, layoutScene, openingBox } from "./systemMapLayout";
import { buildSystem, type Place, type SystemFile, type SystemGraph, type SystemModel } from "./systemMapModel";
import { buildScene } from "./systemMapScene";
import { useCanvasColumns, useSystemMapSearch, useSystemMapView } from "./useSystemMapView";
import "./systemMap.css";

export type { SystemFile, SystemGraph } from "./systemMapModel";

type SystemMapProps = {
  graph: SystemGraph; onInspect: (file: SystemFile) => void; selectedId?: string; overlay?: MapImpact; notice?: MapNotice;
  /** Labels of the whole workspace. Without them, only the repositories of the graph are told apart. */
  labels?: RepositoryLabels;
};

const sizes = { "--system-head": `${CARD_HEAD}px`, "--system-foot": `${CARD_FOOT}px` } as CSSProperties;

export function SystemMap({ graph, onInspect, selectedId, overlay, notice, labels: known }: SystemMapProps) {
  const locale = useLocale();
  const searchId = useId();
  const labels = useMemo(() => known ?? repositoryLabels(graph.repositories), [known, graph]);
  const model = useMemo(() => buildSystem(graph, labels), [graph, labels]);
  const impact = useMemo(() => buildImpactView(model, graph.workspace_id, overlay), [model, graph, overlay]);
  const [wantedKind, setKind] = useState<MarkKind | null>(null);
  const kind = wantedKind && impact?.found[wantedKind]?.places.length ? wantedKind : null;
  const { canvas, columns } = useCanvasColumns();
  const view = useSystemMapView(model, graph, selectedId);
  const search = useSystemMapSearch(model);
  const { scope, page, picked, target } = view;
  const scene = useMemo(() => buildScene(model, scope, page), [model, scope, page]);
  const layout = useMemo(() => layoutScene(scene, columns), [scene, columns]);
  const focus = useMemo(() => openingBox(layout, target.id), [layout, target]);
  const open = (next: Place) => { search.close(); view.show(next); };

  if (!model.root.children.length) {
    return <p className="system-map__empty">{text(locale, "There are no files to show yet.", "Es gibt noch keine Dateien zum Anzeigen.")}</p>;
  }
  return (
    <div className="system-map" style={sizes}>
      {notice && !impact ? <p role="status" className="system-map__notice">{notice.label}. {notice.hint}</p> : null}
      {impact ? (
        <MapImpactSummary graph={graph} model={model} impact={impact} overlay={overlay} notice={notice} labels={labels}
          kind={kind} onKind={setKind} onOpen={open} />
      ) : null}
      <MapPosition view={view} page={scene.page} marks={impact?.marks.get(scope.id)} search={search} searchId={searchId}
        isRoot={scope === model.root} onOpen={open} />
      <MapSearch search={search} searchId={searchId} model={model} onOpen={open} />
      <div className="system-map__body">
        <div ref={canvas} className="system-map__canvas">
          <ArchitectureViewport width={layout.width} height={layout.height} focus={focus}>
            <SceneView scene={scene} layout={layout} picked={picked} impact={impact} kind={kind} onPick={view.pick} onOpen={open} onTurn={view.turn} />
          </ArchitectureViewport>
          <Legend />
        </div>
        <Details key={picked ?? scope.id + scene.page} heading={view.details} model={model} scene={scene} picked={picked} onInspect={onInspect} onOpen={open}
          onPick={view.pickInDetails} />
      </div>
    </div>
  );
}

/** The inspected file with its repository, or the host's own words for the change. */
function impactLabel(graph: SystemGraph, overlay?: MapImpact) {
  if (!overlay?.impact || !overlay.label) return overlay?.label;
  const repository = graph.repositories.find((repo) => repo.id === overlay.impact?.repository_id);
  return [repository?.name, overlay.label].filter(Boolean).join(" / ");
}

function MapImpactSummary({ graph, model, impact, overlay, notice, labels, kind, onKind, onOpen }: {
  graph: SystemGraph; model: SystemModel; impact: ImpactView; overlay?: MapImpact; notice?: MapNotice; labels: RepositoryLabels;
  kind: MarkKind | null; onKind: (kind: MarkKind | null) => void; onOpen: (place: Place) => void;
}) {
  return (
    <ImpactSummary labels={labels} notice={notice} whole={overlay?.whole} incompleteDiff={overlay?.incompleteDiff} impact={impact}
      label={impactLabel(graph, overlay)} kind={kind} onKind={onKind}>
      {(places, label) => (
        <Paged key={label} items={places} label={label}>{(item) => <PlaceButton place={item} model={model} onOpen={onOpen} />}</Paged>
      )}
    </ImpactSummary>
  );
}
