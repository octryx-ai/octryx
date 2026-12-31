import { useEffect } from "react";

import { modelLookupDevice, type DeviceAccess } from "./deviceAccess";
import {
  keptModel, modelPillText, modelSelectValue, REPEATED_MODEL, repeatedModelLabel, type DeviceModels,
} from "./deviceModelsModel";
import { pickModel, setExecutionTarget, type DeviceTarget } from "../../features/devices/executionTarget";
import { readableModelName } from "../../features/engines/modelNames";
import { useLocale } from "../../i18n/index";
import { runOnCopy } from "./runOnText";
import { useDeviceModelRows } from "./useDeviceModelRows";

// The Model pill next to Profile for a device run (model picker): "device default" (what the device runs
// with when nothing is chosen) and the profile's `/model` rows for this Workspace. The choice is kept per thread
// with the rest of the target; the platform refuses a model outside the rows when the message is sent.
export function DeviceModelPill({ sessionId, projectId, target, disabled, access = "unknown", onSwitch }: {
  sessionId: string | null | undefined;
  projectId: string;
  target: DeviceTarget;
  disabled: boolean;
  access?: DeviceAccess;
  /** Opens the "Run on" list, the only way to another target. */
  onSwitch?: () => void;
}) {
  const copy = runOnCopy(useLocale());
  const { rows, refused } = useDeviceModelRows(projectId, target.profile, modelLookupDevice(access, target.deviceId));
  const unavailable = access === "unlisted" || refused;

  useEffect(() => {
    // A model the new profile does not offer falls back to the device default instead of a refused send.
    // A pool run's model comes from the run and may be missing from the rows (a Codex seat model): it stays.
    if (access === "pool" || !rows || rows.profile !== target.profile) return;
    const kept = keptModel(target.model, rows);
    if (kept !== (target.model ?? "")) setExecutionTarget(sessionId, { ...target, model: kept, modelChosen: false });
  }, [rows, sessionId, target, access]);

  return (
    <>
      <ModelSelect target={target} rows={rows} disabled={disabled || unavailable}
        onPick={(model) => setExecutionTarget(sessionId, pickModel(target, model))} />
      {unavailable ? (
        <div className="device-pop-note" role="status" data-testid="device-target-unavailable">
          {copy.unavailable}{" "}
          {onSwitch ? (
            <button type="button" className="composer-action-button composer-action-button--ghost" disabled={disabled}
              onClick={onSwitch}>{copy.chooseWhere}</button>
          ) : null}
        </div>
      ) : null}
    </>
  );
}

function ModelSelect({ target, rows, disabled, onPick }: {
  target: DeviceTarget;
  rows: DeviceModels | null;
  disabled: boolean;
  onPick: (model: string) => void;
}) {
  const locale = useLocale();
  const copy = runOnCopy(locale);
  const value = modelSelectValue(target.model, target.modelChosen === true);
  return (
    <label className="composer-pill" title={copy.modelTitle}>
      <span className="composer-pill__display">
        <svg viewBox="0 0 24 24" aria-hidden="true" className="device-pill-icon">
          <rect x="6" y="6" width="12" height="12" rx="2" /><path d="M9 2v4M15 2v4M9 18v4M15 18v4M2 9h4M2 15h4M18 9h4M18 15h4" />
        </svg>
        <span>{modelPillText(target.model, rows, locale)}</span>
      </span>
      <select aria-label={copy.model} value={value} disabled={disabled} onChange={(event) => onPick(event.target.value)}>
        <option value="">{modelPillText("", rows, locale)}</option>
        {target.model && value === REPEATED_MODEL ? (
          <option value={REPEATED_MODEL}>{repeatedModelLabel(target.model, rows, locale)}</option>
        ) : null}
        {(rows?.models ?? []).map((model) => (
          <option key={model.id} value={model.id} title={model.description}>{model.label}</option>
        ))}
        {target.model && target.modelChosen && !rows?.models.some((model) => model.id === target.model) ? (
          <option value={target.model}>{readableModelName(target.model)}</option>
        ) : null}
      </select>
    </label>
  );
}
