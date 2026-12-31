// The Model pill of a device job: an empty choice is the device's default, and a bare model id is never shown.

import type { DeviceModels } from "../../features/devices/deviceModelRows";
import { readableModelName } from "../../features/engines/modelNames";
import { text, type Locale } from "../../i18n/index";

export { readDeviceModels, type DeviceModels } from "../../features/devices/deviceModelRows";

/** The choice to keep when the rows change: the current one while it is still offered, else the device default. */
export function keptModel(current: string | undefined, rows: DeviceModels | null): string {
  if (!current) return "";
  if (!rows) return current;
  return rows.models.some((model) => model.id === current) ? current : "";
}

// A row of its own: a select reports no change for its current row, yet picking the running model is a choice.
export const REPEATED_MODEL = "__repeated__";

export function modelSelectValue(model: string | undefined, chosen: boolean): string {
  return model && !chosen ? REPEATED_MODEL : model ?? "";
}

export function repeatedModelLabel(model: string, rows: DeviceModels | null, locale: Locale = "en"): string {
  const name = rows?.models.find((row) => row.id === model)?.label ?? readableModelName(model);
  return `${name} ${text(locale, "(current)", "(aktuell)")}`;
}

export function modelPillText(current: string | undefined, rows: DeviceModels | null, locale: Locale = "en"): string {
  if (!current) return text(locale, "Model: device default", "Modell: Gerätestandard");
  const name = rows?.models.find((model) => model.id === current)?.label ?? readableModelName(current);
  return `${text(locale, "Model", "Modell")}: ${name}`;
}
