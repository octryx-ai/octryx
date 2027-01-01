import { useEffect, useMemo, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import type { GraphRepository } from "./api";
import type { RepositoryLabels } from "./repositoryNames";
import { SystemMap, type SystemFile, type SystemGraph } from "./SystemMap";
import type { MapImpact } from "./systemMapImpact";
import { loadArchitecture } from "./transport";
import { WholeChangeStatus } from "./WholeChangeControls";

type Props = {
  overlay?: MapImpact;
  workspaceId: string;
  selected: string[];
  repositories: GraphRepository[];
  labels: RepositoryLabels;
  onInspect: (file: SystemFile) => void;
  onReload: () => void;
};

type Result = { status: "loading" | "failed" | "changed" } | { status: "ready"; graph: SystemGraph };

/** An impact read at other revisions than the map is unknown here, never partly drawn. The diff keys carry their own revision. */
function overlayFor(graph: SystemGraph, overlay?: MapImpact): MapImpact | undefined {
  const impact = overlay?.impact;
  const whole = overlay?.whole;
  const source = whole?.result ?? impact;
  if (!source) return overlay;
  const revisions = new Map(graph.repositories.map((repo) => [repo.id, repo.revision]));
  const read = [
    ...source.repositories.map((repo) => ({ repository: repo.id, revision: repo.revision })),
    ...source.affected_files, ...source.test_candidates,
    ...(impact ? [{ repository: impact.repository_id, revision: impact.revision }, ...impact.paths] : []),
  ];
  return read.every((item) => item.revision === null || revisions.get(item.repository) === item.revision)
    ? overlay : { ...overlay, impact: undefined, whole: whole && { ...whole, result: undefined }, unavailable: true };
}

// The parent keys this component by workspace and ordered selection. Never reuse a graph across scopes.
export function WorkspaceArchitecture({ workspaceId, selected, repositories, labels, overlay, onInspect, onReload }: Props) {
  const locale = useLocale();
  const [result, setResult] = useState<Result>({ status: "loading" });
  const [selectedId, setSelectedId] = useState<string>();
  useEffect(() => {
    const request = new AbortController();
    const expected = new Map(repositories.map((repo) => [repo.id, repo.revision]));
    loadArchitecture(workspaceId, selected, request.signal).then((graph) => {
      if (request.signal.aborted) return;
      const changed = graph.repositories.some((repo) => expected.get(repo.id) !== repo.revision);
      setResult(changed ? { status: "changed" } : { status: "ready", graph });
    }).catch(() => {
      if (!request.signal.aborted) setResult({ status: "failed" });
    });
    return () => request.abort();
  }, [workspaceId, selected, repositories]);
  const shown = useMemo(() => (result.status === "ready" ? overlayFor(result.graph, overlay) : undefined), [result, overlay]);

  if (result.status === "loading") return <p role="status">{text(locale, "Loading system map…", "Systemkarte wird geladen…")}</p>;
  if (result.status !== "ready") return (
    <div className="code-map__note code-map__note--problem" role="alert">
      <p>{result.status === "changed"
        ? text(locale, "The index changed. Reload to use the latest revision.", "Der Index hat sich geändert. Laden Sie den aktuellen Stand neu.")
        : text(locale, "Unable to load the system map.", "Die Systemkarte konnte nicht geladen werden.")}</p>
      <button type="button" className="code-map__button" onClick={onReload}>{text(locale, "Reload", "Neu laden")}</button>
    </div>
  );
  const { graph } = result;
  const missing = text(locale, "Some files or connections may be missing.", "Dateien oder Verbindungen können fehlen.");
  const limit = graph.limits_reached.length ? text(locale, "Map limited", "Karte begrenzt")
    : graph.status === "partial" ? text(locale, "Incomplete index", "Index unvollständig") : null;
  const notice = limit ? { label: limit, hint: missing } : undefined;
  return (
    <>
      {notice && !graph.files.length ? <p role="status" className="code-map__note">{notice.label}. {notice.hint}</p> : null}
      {shown !== overlay ? (
        <div role="status" className="code-map__note">
          <p>{text(locale, "The index changed since this inspection. Its impact is not shown.",
            "Der Index hat sich seit dieser Untersuchung geändert. Die Auswirkungen werden nicht angezeigt.")}</p>
          <button type="button" className="code-map__button" onClick={onReload}>{text(locale, "Reload", "Neu laden")}</button>
        </div>
      ) : null}
      {graph.files.length ? (
        <SystemMap graph={graph} labels={labels} overlay={shown} notice={notice} selectedId={selectedId} onInspect={(file) => { setSelectedId(file.id); onInspect(file); }} />
      ) : (
        <>
          <p role="status">{text(locale, "No indexed files in this selection.", "Keine indexierten Dateien in dieser Auswahl.")}</p>
          <WholeChangeStatus overlay={shown} labels={labels} />
        </>
      )}
    </>
  );
}
