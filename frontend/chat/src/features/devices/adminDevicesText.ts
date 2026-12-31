// The words of Admin › Platform › Devices in both languages. English comes from the shared device model.
import { formatLocaleDateTime, localTimeZone, text, type Locale } from "../../i18n/index";
import { timeOf } from "../format/dateTime";
import { osLabel, relativeTime, serviceLabel } from "./devicesModel";
import type { AdminDevice } from "./adminDevicesModel";

const MINUTE = 60_000;
const HOUR = 60 * MINUTE;
const DAY = 24 * HOUR;

export function deviceTimeLabel(locale: Locale, iso: string | null, now: number = Date.now()): string {
  if (locale !== "de") return relativeTime(iso, now);
  if (!iso) return "nie";
  const at = timeOf(iso);
  if (at === null) return "unbekannt";
  const span = Math.max(0, now - at);
  if (span < MINUTE) return "gerade eben";
  if (span < HOUR) return `vor ${Math.floor(span / MINUTE)} Min.`;
  if (span < DAY) return `vor ${Math.floor(span / HOUR)} Std.`;
  const days = Math.floor(span / DAY);
  if (days < 7) return days === 1 ? "vor 1 Tag" : `vor ${days} Tagen`;
  return formatLocaleDateTime(locale, at, localTimeZone(), "unbekannt");
}

export const lastSeenLabel = (locale: Locale, device: AdminDevice): string =>
  device.connected ? text(locale, "now", "jetzt") : deviceTimeLabel(locale, device.lastSeenAt);

function serviceText(locale: Locale, kind: string | null): string {
  if (locale === "de" && !kind) return "nicht installiert";
  if (locale === "de" && kind === "foreground") return "im Vordergrund";
  return serviceLabel(kind);
}

export function deviceFacts(locale: Locale, device: AdminDevice): Array<[string, string]> {
  const parallel = device.maxParallelJobs || 1;
  return [
    [text(locale, "Owner", "Besitzer"), device.ownerName],
    [text(locale, "System", "System"), osLabel(device.os)],
    [text(locale, "Client", "Client"), device.clientVersion ?? "—"],
    [text(locale, "Service", "Dienst"), serviceText(locale, device.serviceKind)],
    [text(locale, "Profiles", "Profile"), device.profiles.join(", ") || "—"],
    [text(locale, "Folders", "Ordner"), String(device.folderCount)],
    [text(locale, "Jobs", "Aufträge"), text(locale, `${device.runningJobs} of ${parallel}`, `${device.runningJobs} von ${parallel}`)],
    [text(locale, "Registered", "Registriert"), deviceTimeLabel(locale, device.createdAt)],
    [text(locale, "Last seen", "Zuletzt gesehen"), lastSeenLabel(locale, device)],
    ...(device.revokedAt
      ? [[text(locale, "Revoked", "Widerrufen"), deviceTimeLabel(locale, device.revokedAt)] as [string, string]] : []),
    [text(locale, "Device id", "Geräte-ID"), device.id],
  ];
}

export function runningJobsWarning(locale: Locale, jobs: number): string {
  if (jobs <= 0) return "";
  return text(locale, ` ${jobs} job${jobs === 1 ? " is" : "s are"} running on it now.`,
    jobs === 1 ? " Darauf läuft gerade 1 Auftrag." : ` Darauf laufen gerade ${jobs} Aufträge.`);
}
