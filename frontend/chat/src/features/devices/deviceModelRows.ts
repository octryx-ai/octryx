import { readableModelName } from "../engines/modelNames";

export type DeviceModelOption = { id: string; label: string; source: string; description: string };
export type DeviceModels = { profile: string; models: DeviceModelOption[]; reason: string | null };

const text = (value: unknown): string => (typeof value === "string" ? value : "");

export function readDeviceModels(raw: unknown): DeviceModels | null {
  if (!raw || typeof raw !== "object") return null;
  const item = raw as Record<string, unknown>;
  if (!text(item.profile) || !Array.isArray(item.models)) return null;
  const models = item.models.flatMap((row): DeviceModelOption[] => {
    const value = row && typeof row === "object" ? (row as Record<string, unknown>) : {};
    const id = text(value.id);
    const name = text(value.display_name);
    return id ? [{ id, label: name && name !== id ? name : readableModelName(id), source: text(value.source), description: text(value.description) }] : [];
  });
  return { profile: text(item.profile), models, reason: text(item.reason) || null };
}
