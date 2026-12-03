type ReadJson = <T>(url: string, init?: RequestInit) => Promise<T>;

// The installation setting `flows.allow_seat_generation` (backend services/flows/generation_setting.py), written
// through the runtime settings as `allow_seat_generation`. It only allows the seat; the gateway stays the default.
const RUNTIME_SETTINGS = "/admin/chat/api/panel/runtime-settings";
export const SEAT_GENERATION_FIELD = "allow_seat_generation";

export type SeatGenerationSaveOutcome =
  | { state: "saved"; allowed: boolean }
  | { state: "refused"; allowed: boolean; message: string }
  | { state: "unknown"; message: string };

export function readSeatGenerationAllowed(settings: unknown): boolean {
  return (settings as Record<string, unknown> | null)?.[SEAT_GENERATION_FIELD] !== false;
}

export function loadSeatGenerationAllowed(readJson: ReadJson): Promise<boolean> {
  return readJson<unknown>(RUNTIME_SETTINGS).then(readSeatGenerationAllowed);
}

// A failed response may still have committed the write, so the stored value is read back.
export async function saveSeatGenerationAllowed(readJson: ReadJson, allowed: boolean): Promise<SeatGenerationSaveOutcome> {
  try {
    const updated = await readJson<unknown>(RUNTIME_SETTINGS, {
      method: "PUT",
      body: JSON.stringify({ [SEAT_GENERATION_FIELD]: allowed }),
    });
    return { state: "saved", allowed: readSeatGenerationAllowed(updated) };
  } catch (err) {
    const message = err instanceof Error ? err.message : "The setting could not be saved.";
    try {
      return { state: "refused", allowed: await loadSeatGenerationAllowed(readJson), message };
    } catch {
      return { state: "unknown", message };
    }
  }
}
