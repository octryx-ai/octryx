import { writeback } from "../../providers/workNavigation";
import { text, type Locale } from "../../i18n/index";

// Only labels from the built-in navigation registry. Workspace and provider names are user content.
const de = new Map<string, string>([
  ["Problems", "Probleme"], ["Workspaces", "Arbeitsbereiche"], ["Connections", "Verbindungen"],
  ["MCP servers", "MCP-Server"], ["Calls", "Aufrufe"], ["Databases", "Datenbanken"],
  ["Channels", "Kanäle"], ["Schedules", "Zeitpläne"], ["Schedulers", "Zeitplaner"],
  ["Actions", "Aktionen"], ...(writeback ? [[writeback.label.en, writeback.adminDe] as [string, string]] : []), ["Models", "Modelle"],
  ["Overview", "Übersicht"], ["Providers", "Anbieter"], ["Catalog", "Katalog"],
  ["Defaults", "Standardwerte"], ["Rules", "Regeln"], ["Policies", "Richtlinien"],
  ["Approval rule", "Freigaberegel"], ["Tool & approval policies", "Werkzeuge und Freigaben"],
  ["Command safety", "Befehlssicherheit"], ["Content security", "Inhaltsschutz"],
  ["Classification", "Klassifizierung"], ["People & sign-in", "Personen und Anmeldung"],
  ["Users", "Benutzer"], ["Roles & functions", "Rollen und Funktionen"], ["Roles", "Rollen"],
  ["Functions", "Funktionen"], ["Changes", "Änderungen"], ["Platform access", "Plattformzugriff"],
  ["Groups", "Gruppen"], ["Sign-in", "Anmeldung"], ["Access check", "Zugriff prüfen"],
  ["Platform", "Plattform"], ["Devices", "Geräte"], ["Execution & storage", "Ausführung und Speicher"],
  ["Voice & speech", "Stimme und Sprache"], ["Backup & restore", "Sicherung und Wiederherstellung"],
  ["Corporate identity", "Erscheinungsbild"], ["System prompt texts", "Systemanweisungen"],
  ["Coding engine → Models › Defaults", "Coding-Engine → Modelle › Standardwerte"],
  ["Advanced", "Erweitert"], ["Find", "Finden"], ["Search", "Suche"], ["Explore", "Erkunden"],
  ["Sources", "Quellen"], ["Documents", "Dokumente"], ["Research websites", "Recherche-Websites"],
  ["Research profiles", "Rechercheprofile"], ["Packages", "Pakete"], ["Bindings", "Zuordnungen"],
  ["Memory", "Gedächtnis"], ["Episodes", "Episoden"], ["Engineering knowledge", "Technisches Wissen"],
  ["Structured graph", "Strukturierter Graph"], ["Operate", "Betrieb"], ["Costs", "Kosten"],
  ["Health", "Systemzustand"], ["Runs", "Durchläufe"], ["Govern", "Kontrolle"],
  ["Decisions", "Entscheidungen"], ["Approval", "Freigabe"], ["Audit log", "Prüfprotokoll"],
  ["Compliance audit", "Compliance-Prüfung"], ["Cost", "Kosten"], ["Usage & costs", "Nutzung und Kosten"],
  ["Automation", "Automatisierung"], ["REST API calls", "REST-API-Aufrufe"],
  ["Operations → Problems", "Betrieb → Probleme"], ["Operations → REST API calls", "Betrieb → REST-API-Aufrufe"],
  ["Workflows → Schedules", "Workflows → Zeitpläne"], ["Workflows → Actions", "Workflows → Aktionen"],
  ["Views", "Ansichten"],
]);

export function adminLabel(locale: Locale, label: string): string {
  return text(locale, label, de.get(label) ?? label);
}
