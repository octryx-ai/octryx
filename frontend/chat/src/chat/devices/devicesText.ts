// The words of My settings › Devices in both languages. English comes from the shared device model, so this page and
// the other device lists never drift apart.
import {
  deviceErrorText, deviceStatus, relativeTime, serviceLabel, type MyDevice,
} from "../../features/devices/devicesModel";
import { timeOf } from "../../features/format/dateTime";
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

/** What went wrong, kept as a value so an open message follows the language. */
export type DeviceProblem = "unreadable" | "unavailable" | { error: unknown };

const GERMAN_REFUSALS: Record<string, string> = {
  device_name_taken: "Sie haben bereits ein Gerät mit diesem Namen.",
  device_name_invalid: "Geben Sie einen Namen mit höchstens 80 Zeichen ein.",
  device_folders_platform_cannot_add: "Ordner können nur auf dem Gerät selbst hinzugefügt werden.",
  device_not_found: "Dieses Gerät existiert nicht mehr.",
  device_revoked: "Der Zugriff dieses Geräts wurde widerrufen.",
};

function germanErrorText(error: unknown): string {
  const code = (error as { code?: unknown } | null)?.code;
  return (typeof code === "string" && GERMAN_REFUSALS[code])
    || "Die Änderung konnte nicht gespeichert werden. Versuchen Sie es erneut.";
}

export function deviceProblemText(locale: Locale, problem: DeviceProblem): string {
  if (problem === "unreadable") {
    return text(locale, "The server's answer was not a list of devices.", "Die Antwort des Servers war keine Geräteliste.");
  }
  if (problem === "unavailable") {
    return text(locale, "Your devices could not be loaded.", "Ihre Geräte konnten nicht geladen werden.");
  }
  return locale === "de" ? germanErrorText(problem.error) : deviceErrorText(problem.error);
}

export function deviceStatusText(locale: Locale, device: MyDevice): string {
  if (locale !== "de") return deviceStatus(device).label;
  if (device.paused) return "Pausiert";
  if (!device.connected) return device.needsLogin ? "Anmeldung nötig" : "Offline";
  if (device.runningJobs > 0) return `${device.runningJobs} ${device.runningJobs === 1 ? "Auftrag" : "Aufträge"}`;
  return "Online";
}

export function deviceServiceText(locale: Locale, kind: string | null): string {
  if (locale === "de" && !kind) return "nicht installiert";
  if (locale === "de" && kind === "foreground") return "im Vordergrund";
  return serviceLabel(kind);
}

export function deviceTimeText(locale: Locale, iso: string | null, now: number = Date.now()): string {
  if (locale !== "de") return relativeTime(iso, now);
  if (!iso) return "nie";
  const at = timeOf(iso);
  if (at === null) return "unbekannt";
  // A server clock slightly ahead of this one reads as now, never as a future moment.
  const span = Math.max(0, now - at);
  if (span < MINUTE) return "gerade eben";
  if (span < HOUR) return `vor ${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `vor ${Math.floor(span / HOUR)} Std.`;
  const days = Math.floor(span / DAY);
  if (days < 7) return days === 1 ? "vor 1 Tag" : `vor ${days} Tagen`;
  return formatLocaleDateTime(locale, at, localTimeZone(), "unbekannt");
}
