import { getLocale } from "../../../i18n/index";
import { agoText } from "../../../features/operations/operationsWords";

const LABELS: Record<string, string> = {
  Working: "In Arbeit", Waiting: "Wartend", Paused: "Pausiert", Looping: "Schleife", Silent: "Ohne Rückmeldung",
  "Loop detected · paused": "Schleife erkannt · pausiert", "Needs you": "Eingabe nötig",
  "Jobs refused": "Aufträge abgelehnt", "Stalled job": "Auftrag hängt", "Waiting long": "Lange Wartezeit",
  "Stopped by emergency stop": "Durch Notstopp angehalten", "High cost": "Hohe Kosten",
  "Seat almost used up": "Lizenzkontingent fast erschöpft", Queued: "Eingereiht", Running: "Läuft",
  Completed: "Abgeschlossen", Failed: "Fehlgeschlagen", Blocked: "Blockiert", Cancelled: "Abgebrochen",
};

// The model supplies state captions, sometimes followed by an elapsed time or a person's name.
export function liveState(label: string): string {
  if (getLocale() === "en") return label;
  if (Object.hasOwn(LABELS, label)) return LABELS[label];
  if (label.startsWith("Waits for ")) return `Wartet auf ${label.slice("Waits for ".length)}`;
  const timed = /^(Silent|Needs you) (\d+ (?:min|h|d))$/.exec(label);
  return timed ? `${LABELS[timed[1]]} · ${timed[2]}` : label;
}

export function lastSeen(seconds: number | null): string {
  if (getLocale() === "en") return agoText(seconds);
  if (seconds === null || seconds < 0) return "";
  if (seconds < 5) return "Gerade eben";
  if (seconds < 60) return `Vor ${Math.floor(seconds)} s`;
  if (seconds < 3600) return `Vor ${Math.floor(seconds / 60)} min`;
  if (seconds < 86400) return `Vor ${Math.floor(seconds / 3600)} Std.`;
  const days = Math.floor(seconds / 86400);
  return days === 1 ? "Vor einem Tag" : `Vor ${days} Tagen`;
}
