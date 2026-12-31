import { lazy, Suspense } from "react";

import { FOLD_AT, foldPreview } from "../../features/workflowRun/workflowRunModel";
import { type PayloadView } from "../../features/workflowRun/workflowRunPayloadView";

const MarkdownRenderer = lazy(async () => ({ default: (await import("../../features/markdown/MarkdownRenderer")).MarkdownRenderer }));
const pageTheme = (): "dark" | "light" =>
  typeof document !== "undefined" && document.documentElement?.getAttribute("data-theme") === "light" ? "light" : "dark";

// The typed payload a confirmation decides on: the test contract's criteria with their commands, a drafted
// text, or the facts of the next step; what blocks a confirm is listed, never hidden.
export function RunPayload({ view }: { view: PayloadView | null }) {
  if (!view) return null;
  return (
    <div className="workflow-run-banner__payload">
      <div className="resume-notice__title">{view.heading}</div>
      {view.testAlert ? (
        <div className="resume-notice__body">
          <strong>{view.testAlert}</strong>
        </div>
      ) : null}
      {view.missing ? (
        <div className="resume-notice__body">{view.missing}</div>
      ) : null}
      {view.lines.length ? (
        <ul className="workflow-run-list">
          {view.lines.map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      ) : null}
      {view.markdown ? (
        <div className="workflow-run-banner__markdown" data-testid="run-payload-markdown">
          <Suspense fallback={<pre className="workflow-run-banner__text">{view.markdown}</pre>}>
            <MarkdownRenderer content={view.markdown} theme={pageTheme()} />
          </Suspense>
        </div>
      ) : null}
      {view.text && view.text.length > FOLD_AT ? (
        <details className="workflow-run-banner__fold" data-testid="run-payload-fold">
          <summary>
            <pre className="workflow-run-banner__text">{foldPreview(view.text)}</pre>
            <span className="workflow-run-banner__fold-more">Show the whole answer ({view.text.length.toLocaleString()} characters)</span>
          </summary>
          <pre className="workflow-run-banner__text">{view.text}</pre>
        </details>
      ) : view.text ? (
        <pre className="workflow-run-banner__text">{view.text}</pre>
      ) : null}
      {view.blockers.length ? (
        <ul className="workflow-run-list" aria-label="Not yet confirmable">
          {view.blockers.map((line) => (
            <li key={line} className="workspace__error">
              {line}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}
