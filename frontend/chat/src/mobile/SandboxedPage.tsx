// A page a session made, shown sandboxed on the phone; the rules are in pagePolicy.ts.

import { useState, type ReactNode } from "react";
import { pageSrcDoc } from "./pagePolicy";
import { useSheetFocus } from "./useSheetFocus";

export function SandboxedPage({ html, title }: { html: string; title: string }) {
  const [full, setFull] = useState(false);
  const [source, setSource] = useState(false);
  const frame = (
    <iframe
      className={full ? "m-page-frame m-page-frame-full" : "m-page-frame"}
      title={title}
      sandbox="allow-scripts"
      referrerPolicy="no-referrer"
      srcDoc={pageSrcDoc(html)}
    />
  );
  return (
    <div className="m-page">
      <p className="m-muted m-page-label">Shielded preview · {title}</p>
      <div className="m-page-bar">
        <button type="button" className="m-copy" onClick={() => setFull(true)}>
          Full screen
        </button>
        <button type="button" className="m-copy" onClick={() => setSource((value) => !value)}>
          {source ? "Page" : "Source"}
        </button>
      </div>
      {source ? <pre>{html}</pre> : !full && frame}
      {full && <FullPage title={title} frame={frame} onClose={() => setFull(false)} />}
    </div>
  );
}

function FullPage({ title, frame, onClose }: { title: string; frame: ReactNode; onClose: () => void }) {
  const panel = useSheetFocus(onClose);
  return (
    <div ref={panel} className="m-page-overlay" role="dialog" aria-modal="true" aria-label={title} tabIndex={-1}>
      <div className="m-page-overlay-bar">
        <strong>{title}</strong>
        <button type="button" className="m-copy" onClick={onClose}>
          Close
        </button>
      </div>
      {frame}
    </div>
  );
}
