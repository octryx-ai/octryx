import { currentText } from "./opsText";

// The fixed names the Health route sends for its groups and for the pages that own a fix. Component names and
// details are data and stay as sent; a name that is not listed here does too.
const GERMAN: Readonly<Record<string, string>> = {
  Platform: "Plattform",
  Connections: "Verbindungen",
  "Syncs & intakes": "Synchronisierungen und Eingänge",
  Providers: "Anbieter",
  "Providers (last 1 h)": "Anbieter (letzte Stunde)",
  "Background jobs": "Hintergrundaufgaben",
  "Runtime → Execution & storage": "Laufzeit → Ausführung und Speicher",
  "Runtime → Providers": "Laufzeit → Anbieter",
  "Automation → Schedulers": "Automatisierung → Zeitplaner",
  "Automation → Actions": "Automatisierung → Aktionen",
  "Automation → Connectors": "Automatisierung → Konnektoren",
  "Knowledge → Sources": "Wissen → Quellen",
  "Agents → Connected clients": "Agenten → Verbundene Clients",
};

export const healthName = (name: string) => currentText(name, Object.hasOwn(GERMAN, name) ? GERMAN[name] : name);

export const openFixText = (label: string) => currentText(`Open ${label}`, `${healthName(label)} öffnen`);
