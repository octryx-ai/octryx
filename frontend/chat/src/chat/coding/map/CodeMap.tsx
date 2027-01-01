import { indexedSide, type ReviewStart } from "../changes/reviewImpactModel";

import { text, useLocale } from "../../../i18n/index";
import { CodeMapWorkbench } from "./CodeMapWorkbench";
import { useWorkspaceSummary } from "./useCodeMap";
import { indexedFiles, requestedFiles } from "./wholeChangeImpact";
import "./codeMap.css";

export function CodeMap({ workspaceId, review }: { workspaceId: string; review?: ReviewStart }) {
  const locale = useLocale();
  return (
    <section className="code-map" aria-label={text(locale, "Code map", "Codekarte")}>
      {workspaceId ? <WorkspaceCodeMap key={workspaceId} workspaceId={workspaceId} review={review} />
        : <p className="code-map__note">{text(locale, "Select a Workspace first.", "Wähle zuerst einen Arbeitsbereich.")}</p>}
    </section>
  );
}

function WorkspaceCodeMap({ workspaceId, review }: { workspaceId: string; review?: ReviewStart }) {
  const locale = useLocale();
  const { state, reload } = useWorkspaceSummary(workspaceId);
  if (state.phase === "loading") {
    return <p className="code-map__note" role="status">{text(locale, "Reading the repositories…", "Repositories werden gelesen…")}</p>;
  }
  if (state.phase === "error") {
    return (
      <div className="code-map__note code-map__note--problem" role="alert">
        <p>{text(locale, "The code map could not be loaded.", "Die Codekarte konnte nicht geladen werden.")}</p>
        {state.detail ? <p className="code-map__detail">{state.detail}</p> : null}
        <button type="button" className="code-map__button" onClick={reload}>{text(locale, "Try again", "Erneut versuchen")}</button>
      </div>
    );
  }
  if (!state.summary.repositories.length) {
    return (
      <div className="code-map__note">
        <p>{text(locale, "No repositories are visible in this workspace.",
          "In diesem Arbeitsbereich sind keine Repositorys sichtbar.")}</p>
        <div className="code-map__actions">
          <a className="code-map__button code-map__button--main"
            href={"?" + new URLSearchParams({ area: "coding", coding_view: "repositories", workspace_id: workspaceId })}>
            {text(locale, "Open repositories", "Repositorys öffnen")}
          </a>
          <button type="button" className="code-map__button" onClick={reload}>{text(locale, "Reload", "Neu laden")}</button>
        </div>
      </div>
    );
  }
  const { repositories } = state.summary;
  const point = review ? indexedSide(review, repositories) : null;
  const workbench = <CodeMapWorkbench workspaceId={workspaceId} summary={state.summary} onReload={reload} whole={review?.whole} openMap={review?.openMap}
    incompleteDiff={review?.incompleteDiff} changed={review?.changed} point={point} />;
  const unmatched = review && !point && (review.before || review.after);
  // The other files of the review can still be on the map, and history can still say something about this one.
  const ids = repositories.map((item) => item.id);
  const wholeKnown = unmatched && review?.whole && requestedFiles(review.whole, ids, indexedFiles(review.whole, ids, repositories)).length > 0;
  return <>
    {unmatched ? <div className="code-map__note" role="status">
      {text(locale, "No matching commit is indexed for this file. Its impact is unknown.",
        "Für diese Datei ist kein passender Commit indexiert. Die Auswirkungen sind unbekannt.")}
      <button type="button" className="code-map__button" onClick={reload}>{text(locale, "Reload", "Neu laden")}</button>
    </div> : null}
    {!unmatched || wholeKnown ? workbench : null}
  </>;
}
