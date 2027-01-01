// The turn's options on a Mac, as in Claude Code: the model, the effort and the permission mode.
// Bypass still runs the platform's checks; the chosen options are kept per chat on this phone.

import { useEffect, useMemo, useState, type ReactNode } from "react";
import {
  modelSelectValue,
  readDeviceModels,
  REPEATED_MODEL,
  repeatedModelLabel,
  type DeviceModels,
} from "../chat/devices/api";
import { POOL_DEVICE_ID } from "../features/devices/executionTarget";
import { readableModelName } from "../features/engines/modelNames";
import { text, useLocale, type Locale } from "../i18n/index";
import { loadDeviceModels, loadPolicy } from "./mobileApi";
import { defaultModelText, effortText, modeText } from "./mobileChatText";
import {
  EFFORT_CHOICES, MODE_CHOICES, modeChoices, modelChosenOn, modelPickPatch, readSessionModes, type TurnOptions,
} from "./mobileTurnOptions";
import { TurnDisclosure } from "./TurnDisclosure";

type TurnOptionsBarProps = {
  options: TurnOptions;
  onChange: (patch: Partial<TurnOptions>) => void;
  projectId: string;
  profile: string;
  deviceId: string;
  // A choice the caller adds (a new chat's billing): its field, and its value in the folded line.
  children?: ReactNode;
  summaryLead?: string;
};
type Choices = { models: DeviceModels | null; modes: { id: string; label: string }[] };

const BYPASS = "bypassPermissions";

function ModelRows({ model, repeated, models }: { model: string; repeated: boolean; models: DeviceModels | null }) {
  const locale = useLocale();
  const current = repeated ? repeatedModelLabel(model, models) : "";
  return (
    <>
      <option value="">{defaultModelText(locale)}</option>
      {repeated ? (
        <option value={REPEATED_MODEL}>{text(locale, current, current.replace(/ \(current\)$/, " (aktuell)"))}</option>
      ) : null}
      {(models?.models ?? []).map((row) => (
        <option key={row.id} value={row.id}>
          {row.label}
        </option>
      ))}
    </>
  );
}

function useTurnChoices({ options, onChange, projectId, profile, deviceId }: TurnOptionsBarProps): Choices {
  const [models, setModels] = useState<DeviceModels | null>(null);
  const [sessionModes, setSessionModes] = useState<string[] | null>(null);
  useEffect(() => {
    if (!projectId) return;
    let cancelled = false;
    loadPolicy(projectId).then(
      (raw) => !cancelled && setSessionModes(readSessionModes(raw)),
      () => !cancelled && setSessionModes(null),
    );
    return () => {
      cancelled = true;
    };
  }, [projectId]);
  const modes = useMemo(() => modeChoices(sessionModes), [sessionModes]);
  useEffect(() => {
    // A mode the person's role does not allow here falls back to the first allowed one (viewer: Plan only).
    if (modes.length && !modes.some((m) => m.id === options.permissionMode))
      onChange({ permissionMode: modes[0].id });
  }, [modes, options.permissionMode, onChange]);
  useEffect(() => {
    if (!projectId || !profile || !deviceId) return;
    let cancelled = false;
    // The pool is no device: its models are asked for without one.
    loadDeviceModels(projectId, profile, deviceId === POOL_DEVICE_ID ? "" : deviceId).then(
      (raw) => !cancelled && setModels(readDeviceModels(raw)),
      () => !cancelled && setModels(null),
    );
    return () => {
      cancelled = true;
    };
  }, [projectId, profile, deviceId]);
  return { models, modes };
}

function chosenText(locale: Locale, { options, summaryLead }: TurnOptionsBarProps, models: DeviceModels | null): string {
  const { model, effort, permissionMode } = options;
  const effortChoice = effort ? EFFORT_CHOICES.find((choice) => choice.id === effort) : undefined;
  const mode = MODE_CHOICES.find((choice) => choice.id === permissionMode);
  return [
    summaryLead,
    model ? models?.models.find((row) => row.id === model)?.label ?? readableModelName(model) : defaultModelText(locale),
    effortChoice && effortText(locale, effortChoice),
    mode ? modeText(locale, mode) : permissionMode,
  ]
    .filter(Boolean)
    .join(" · ");
}

function TurnSelects({ options, onChange, deviceId, models, modes }: TurnOptionsBarProps & Choices) {
  const locale = useLocale();
  const modelValue = modelSelectValue(options.model, modelChosenOn(options, deviceId));
  return (
    <div
      className="m-options"
      role="group"
      aria-label={text(locale, "Options for the next message", "Optionen für die nächste Nachricht")}
    >
      <select
        aria-label={text(locale, "Model", "Modell")}
        value={modelValue}
        onChange={(event) => onChange(modelPickPatch(event.target.value, deviceId))}
      >
        <ModelRows model={options.model} repeated={modelValue === REPEATED_MODEL} models={models} />
      </select>
      <select
        aria-label={text(locale, "Effort", "Aufwand")}
        value={options.effort}
        onChange={(event) => onChange({ effort: event.target.value })}
      >
        {EFFORT_CHOICES.map((choice) => (
          <option key={choice.id} value={choice.id}>{effortText(locale, choice)}</option>
        ))}
      </select>
      <select
        aria-label={text(locale, "Permission mode", "Berechtigungsmodus")}
        value={options.permissionMode}
        className={options.permissionMode === BYPASS ? "m-warn-select" : undefined}
        onChange={(event) => onChange({ permissionMode: event.target.value })}
      >
        {modes.map((choice) => (
          <option key={choice.id} value={choice.id}>{modeText(locale, choice)}</option>
        ))}
      </select>
    </div>
  );
}

export function TurnOptionsBar(props: TurnOptionsBarProps) {
  const locale = useLocale();
  const choices = useTurnChoices(props);
  const bypass = props.options.permissionMode === BYPASS;
  return (
    <>
      <TurnDisclosure
        label={text(locale, "Options", "Optionen")}
        summary={chosenText(locale, props, choices.models)}
        warn={bypass}
      >
        {props.children}
        <TurnSelects {...props} {...choices} />
      </TurnDisclosure>
      {/* Outside the fold: a warning is never hidden. */}
      {bypass ? (
        <p className="m-note m-turn-note">
          {text(
            locale,
            "Bypass runs without the sandbox on your device. The platform still checks every call, but this mode does "
              + "not protect your device against the agent itself.",
            "Bypass läuft ohne Sandbox auf deinem Gerät. Die Plattform prüft weiterhin jeden Aufruf, aber dieser Modus "
              + "schützt dein Gerät nicht vor dem Agenten selbst.",
          )}
        </p>
      ) : null}
    </>
  );
}
