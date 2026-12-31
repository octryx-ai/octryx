// "Use my own seat" on the flow-from-words form: shown only when the installation allows seat generation
// (`seat_generation_allowed` from the flow settings); off means the company default model.
import { useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { useFlowText } from "./flowText";
import { settingsPath } from "./workFlowsModel";

export function SeatToggle({ workspaceId, on, onChange }: {
  workspaceId: string; on: boolean; onChange: (on: boolean) => void;
}) {
  const { t } = useFlowText();
  const [allowed, setAllowed] = useState(false);
  useEffect(() => {
    let cancelled = false;
    readJson(settingsPath(workspaceId))
      .then((payload) => {
        const open = (payload as { seat_generation_allowed?: unknown } | null)?.seat_generation_allowed === true;
        if (!cancelled) setAllowed(open);
        if (!cancelled && !open) onChange(false);
      })
      .catch(() => { if (!cancelled) { setAllowed(false); onChange(false); } });
    return () => { cancelled = true; };
  }, [workspaceId, onChange]);
  if (!allowed) return null;
  return (
    <label className="admin-panel__checkbox" data-testid="work-flows-seat">
      <input type="checkbox" checked={on} onChange={() => onChange(!on)} />
      <span>
        {t("Use my own seat", "Meinen eigenen Seat verwenden")}
        <span className="work-flows__hint">{t(" (your device must be online; no fallback to the company model)",
          " (dein Gerät muss online sein; kein Ausweichen auf das Firmenmodell)")}</span>
      </span>
    </label>
  );
}
