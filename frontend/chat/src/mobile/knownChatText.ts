// German for the fixed sentences the chat pages keep as state (errors, a job's end, pool and file messages), looked up
// while rendering so an open page follows a language change. Anything else, such as a server's own words, stays as sent.

import type { Locale } from "../i18n/index";

const GERMAN = new Map<string, string>([
  // Loading and sending
  ["The chat did not start.", "Der Chat wurde nicht gestartet."],
  ["This message is still being sent.", "Diese Nachricht wird noch gesendet."],
  ["The message was not sent.", "Die Nachricht wurde nicht gesendet."],
  ["No answer arrived. It may have gone through: check before you try again.",
    "Es kam keine Antwort. Die Nachricht ist vielleicht angekommen: Prüfe das, bevor du es erneut versuchst."],
  ["Could not load the chat.", "Der Chat konnte nicht geladen werden."],
  ["It could not be taken over.", "Die Übernahme hat nicht geklappt."],
  ["The platform could not be reached. Is the VPN on?", "Die Plattform ist nicht erreichbar. Ist das VPN an?"],
  ["Your access changed: this account may not use the platform now. Ask an administrator.",
    "Dein Zugriff hat sich geändert: Dieses Konto darf die Plattform derzeit nicht nutzen. Frage eine Administratorin oder einen Administrator."],
  ["This page starts over in the other Workspace. Anything you entered and have not saved or sent is lost.",
    "Diese Seite beginnt im anderen Arbeitsbereich von vorn. Was du eingegeben und nicht gespeichert oder gesendet hast, geht verloren."],
  // Session pool
  ["Put into the session pool", "In den Sitzungspool geben"],
  ["In the session pool: whoever can run it may take it over",
    "Im Sitzungspool: Wer die Sitzung ausführen kann, darf sie übernehmen"],
  ["Putting into the pool…", "Wird in den Pool gegeben…"],
  // Files and artifacts
  ["Loading…", "Wird geladen…"],
  ["The file is gone.", "Die Datei ist nicht mehr da."],
  ["The preview could not be loaded.", "Die Vorschau konnte nicht geladen werden."],
  ["Open it in the web to see this file.", "Öffne diese Datei im Web, um sie zu sehen."],
  ["Fetching from your Mac…", "Wird von deinem Mac geholt…"],
  ["The file could not be fetched.", "Die Datei konnte nicht geholt werden."],
  ["Octryx is paused on your Mac.", "Octryx ist auf deinem Mac pausiert."],
  ["Runs on Macs are switched off right now.", "Ausführungen auf Macs sind derzeit ausgeschaltet."],
  ["Wait for the files you already opened.", "Warte auf die Dateien, die du schon geöffnet hast."],
  ["Your Mac did not answer. Is it online?", "Dein Mac hat nicht geantwortet. Ist er online?"],
  ["This looks like a secret; it stays on your Mac.", "Das sieht nach einem Geheimnis aus und bleibt auf deinem Mac."],
  ["Larger than 10 MB; open it on your Mac.", "Größer als 10 MB; öffne die Datei auf deinem Mac."],
  ["The file is no longer on your Mac.", "Die Datei ist nicht mehr auf deinem Mac."],
  ["This file was not made in this chat.", "Diese Datei ist nicht in diesem Chat entstanden."],
  ["Retry", "Erneut versuchen"],
  ["Download", "Herunterladen"],
  // A job's state
  ["Waiting for a server runner", "Wartet auf einen Server-Runner"],
  ["Cancelled", "Abgebrochen"],
  ["Starting on the device", "Startet auf dem Gerät"],
  ["Stopping", "Wird gestoppt"],
  ["Running", "Läuft"],
  ["Done", "Fertig"],
  ["Stopped", "Gestoppt"],
  ["Done: CI pipeline ran", "Fertig: CI-Pipeline ist gelaufen"],
  ["Interrupted — send again", "Unterbrochen — sende erneut"],
  ["Device lost: it did not come back in time", "Gerät verloren: Es hat sich nicht rechtzeitig zurückgemeldet"],
  // Why a job ended
  ["the device went offline", "das Gerät ging offline"],
  ["the device is paused", "das Gerät ist pausiert"],
  ["the device runs as many chats as it allows", "auf dem Gerät laufen schon so viele Chats wie erlaubt"],
  ["the folder is not allowed on the device", "der Ordner ist auf dem Gerät nicht erlaubt"],
  ["the profile is not available on the device", "das Profil ist auf dem Gerät nicht verfügbar"],
  ["stopped by you", "von dir gestoppt"],
  ["the device was paused", "das Gerät wurde pausiert"],
  ["the job ran longer than the Workspace allows", "der Auftrag lief länger, als der Arbeitsbereich erlaubt"],
  ["the Workspace does not allow the seat profile", "der Arbeitsbereich erlaubt das Abo-Profil nicht"],
  ["the Workspace does not allow Codex with a ChatGPT subscription", "der Arbeitsbereich erlaubt Codex mit einem ChatGPT-Abo nicht"],
  ["octryx-claude on the device needs an update", "octryx-claude auf dem Gerät braucht ein Update"],
  ["Claude Code is not installed on the device", "Claude Code ist auf dem Gerät nicht installiert"],
  ["Claude Code on the device did not start in time (see `octryx-claude device logs`)",
    "Claude Code ist auf dem Gerät nicht rechtzeitig gestartet (siehe `octryx-claude device logs`)"],
  ["Claude Code on the device did not start (see `octryx-claude device logs`)",
    "Claude Code ist auf dem Gerät nicht gestartet (siehe `octryx-claude device logs`)"],
  ["the model id is not valid", "die Modell-ID ist ungültig"],
  ["the device's profile does not offer that model", "das Profil des Geräts bietet dieses Modell nicht an"],
  ["the model gateway (LiteLLM) could not serve it — send again once it answers",
    "das Modell-Gateway (LiteLLM) konnte nicht antworten — sende erneut, sobald es wieder erreichbar ist"],
  ["the model gateway (LiteLLM) refused the platform's credential — ask your administrator",
    "das Modell-Gateway (LiteLLM) hat die Zugangsdaten der Plattform abgelehnt — frage die Administration"],
]);

// Sentences with a reason behind them: the head is ours, the reason may be the server's.
const HEADS = new Map<string, string>([
  ["Failed", "Fehlgeschlagen"],
  ["Not started", "Nicht gestartet"],
  ["Ended", "Beendet"],
  ["Not in the pool", "Nicht im Pool"],
]);

export function knownText(locale: Locale, english: string): string {
  if (locale === "en") return english;
  const whole = GERMAN.get(english);
  if (whole) return whole;
  const split = english.indexOf(": ");
  const head = split > 0 ? HEADS.get(english.slice(0, split)) : undefined;
  if (!head) return english;
  const reason = english.slice(split + 2);
  return `${head}: ${GERMAN.get(reason) ?? reason}`;
}

/** A job's state line; the one sentence that names the Mac and its folder is written out here. */
export function jobStateText(
  locale: Locale,
  label: string,
  job: { statusReason?: string | null; deviceName: string; folder: string },
): string {
  if (locale === "de" && job.statusReason === "device_folder_not_accessible" && label.startsWith("Not started: "))
    return `Nicht gestartet: Der Hintergrunddienst auf ${job.deviceName} darf ${job.folder} nicht lesen. Erlaube den `
      + "Zugriff in den Systemeinstellungen des Geräts oder nutze einen Ordner in deinem Home-Verzeichnis.";
  return knownText(locale, label);
}
