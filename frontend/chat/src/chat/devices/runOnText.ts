// English and German text of the "Run on" control and its device fields. Names of devices, folders, models and profiles
// ("governed", "seat") are data and stay as they are.
import { deviceStatus, osLabel, type MyDevice } from "../../features/devices/devicesModel";
import { text, type Locale } from "../../i18n/index";
import { deviceTimeText } from "./devicesText";

export function runOnCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    where: t("Where this request runs", "Wo diese Anfrage läuft"),
    platform: t("Platform", "Plattform"),
    serverHint: t("Platform agent, Workspace connectors and knowledge — as today",
      "Plattform-Agent, Konnektoren und Wissen des Arbeitsbereichs — wie bisher"),
    myDevices: t("My devices", "Eigene Geräte"),
    loadFailed: t("Your devices could not be loaded. Close and reopen this list to try again.",
      "Die eigenen Geräte konnten nicht geladen werden. Zum erneuten Versuch die Liste schließen und wieder öffnen."),
    noDevice: t("No device is connected yet.", "Noch kein Gerät ist verbunden."),
    onlyOwn: t("Only your own devices are listed.", "Nur eigene Geräte sind aufgeführt."),
    manage: t("Manage devices →", "Geräte verwalten →"),
    unlisted: t("not in your devices", "kein eigenes Gerät"),
    folder: t("Working folder", "Arbeitsordner"),
    folderTitle: t("Working folder on the device (from the device allowlist)",
      "Arbeitsordner auf dem Gerät (aus der Freigabeliste des Geräts)"),
    noFolder: t("No folder allowed", "Kein Ordner erlaubt"),
    profile: t("Profile", "Profil"),
    profileTitle: t("octryx-claude profile on the device", "octryx-claude-Profil auf dem Gerät"),
    seatProfile: t("Profile: seat (your subscription)", "Profil: seat (eigenes Abo)"),
    model: t("Model", "Modell"),
    modelTitle: t("Model Claude Code runs with on the device (from the profile's /model list)",
      "Modell, mit dem Claude Code auf dem Gerät läuft (aus der /model-Liste des Profils)"),
    unavailable: t(
      "This chat's saved run location is not one of your devices, so its models cannot be listed. Messages are not moved elsewhere on their own.",
      "Der gespeicherte Ausführungsort dieses Chats gehört nicht zu den eigenen Geräten, daher können seine Modelle nicht aufgelistet werden. Nachrichten werden nicht von selbst an einem anderen Ort ausgeführt.",
    ),
    chooseWhere: t("Choose where to run", "Ausführungsort wählen"),
  };
}

function loadText(locale: Locale, { runningJobs, maxParallelJobs }: MyDevice): string {
  if (runningJobs <= 0) return text(locale, "idle", "bereit");
  return text(locale, `${runningJobs} running (limit ${maxParallelJobs})`,
    `${runningJobs} ${runningJobs === 1 ? "läuft" : "laufen"} (Limit ${maxParallelJobs})`);
}

/** The line under a device's name: its system, whether it can be picked, its load and its profiles. */
export function deviceLineText(locale: Locale, device: MyDevice): string {
  const system = osLabel(device.os);
  const { offline } = deviceStatus(device);
  if (device.needsLogin && offline) {
    return `${system} · ${text(locale,
      "needs login — re-enable it there (octryx-claude device disable, then device enable)",
      "Anmeldung nötig — dort erneut aktivieren (octryx-claude device disable, dann device enable)")}`;
  }
  if (offline) {
    const seen = deviceTimeText(locale, device.lastSeenAt);
    return `${system} · ${text(locale, `offline since ${seen} — not selectable`,
      `offline · zuletzt gesehen: ${seen} — nicht auswählbar`)}`;
  }
  if (device.paused) return `${system} · ${text(locale, "paused — not selectable", "pausiert — nicht auswählbar")}`;
  const profiles = device.profiles.includes("seat") && device.seatLogin
    ? text(locale, "seat or governed", "seat oder governed")
    : text(locale, "governed only", "nur governed");
  return `${system} · online · ${loadText(locale, device)} · ${profiles}`;
}
