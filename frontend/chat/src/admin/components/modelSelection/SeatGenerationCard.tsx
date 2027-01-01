import { useEffect, useState } from "react";

import { readJson } from "../../../features/format/adminPanelHelpers";
import { loadSeatGenerationAllowed, saveSeatGenerationAllowed } from "./seatGeneration";

type Status = { tone: "ok" | "error"; text: string } | null;

// Models › Defaults › Task models: whether people may generate a flow on their own seat. Saved on its own with a
// narrow PUT; each person still chooses the seat per generation.
export function SeatGenerationCard() {
  const [allowed, setAllowed] = useState<boolean | null>(null);
  const [loadFailed, setLoadFailed] = useState(false);
  const [saving, setSaving] = useState(false);
  const [status, setStatus] = useState<Status>(null);

  useEffect(() => {
    let cancelled = false;
    loadSeatGenerationAllowed(readJson)
      .then((loaded) => { if (!cancelled) setAllowed(loaded); })
      .catch(() => { if (!cancelled) setLoadFailed(true); });
    return () => { cancelled = true; };
  }, []);

  const change = async (next: boolean) => {
    setSaving(true);
    setStatus(null);
    const outcome = await saveSeatGenerationAllowed(readJson, next);
    if (outcome.state !== "unknown") setAllowed(outcome.allowed);
    setStatus(outcome.state === "saved" ? { tone: "ok", text: "Saved." } : { tone: "error", text: outcome.message });
    setSaving(false);
  };

  return (
    <section className="admin-panel__card" aria-label="Flow generation on a seat" data-testid="seat-generation-card">
      <div className="admin-panel__section-header"><span>Flow generation</span></div>
      {loadFailed ? <p className="admin-panel__error" role="alert">The setting could not be read. Reload the page.</p> : null}
      {allowed !== null ? (
        <label className="admin-panel__checkbox">
          <input type="checkbox" data-testid="seat-generation-allowed" checked={allowed} disabled={saving}
            onChange={(e) => void change(e.target.checked)} />
          Let people generate flows on their own seat
        </label>
      ) : null}
      <p className="admin-panel__hint">
        The company default model stays the default. When this is on, a person can choose their own seat for one
        generation; it then needs their device online, with no fallback to the company model.
      </p>
      {status ? (
        <p className={status.tone === "ok" ? "admin-panel__success" : "admin-panel__error"}
          role={status.tone === "ok" ? "status" : "alert"}>
          {status.text}
        </p>
      ) : null}
    </section>
  );
}
