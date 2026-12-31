import { getLocale } from "../../i18n/index";
import type { AdminChannelRow } from "./channelTypes";

/** A channel without config fields has no form: its configuration is only ever edited as JSON. */
export function hasConfigForm(channel: AdminChannelRow): boolean {
  return channel.config_fields.length > 0;
}

// English keeps the parser's message; it has no German form, so German gets a sentence of ours.
export function parseConfigJson(json: string): Record<string, unknown> {
  try {
    return JSON.parse(json) as Record<string, unknown>;
  } catch (err) {
    if (getLocale() === "de") throw new Error("Die Konfiguration ist kein gültiges JSON.");
    throw err;
  }
}
