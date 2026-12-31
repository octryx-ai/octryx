import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { KnowledgePackage } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { packageReadiness } from "./packageListModel";

const GERMAN_WORDS: Record<string, string> = {
  draft: "Entwurf", syncing: "wird aufgenommen", ready: "bereit", failed: "fehlgeschlagen",
  proposed: "vorgeschlagen", accepted: "akzeptiert", rejected: "abgelehnt", ingested: "aufgenommen",
  source_not_trusted: "Quelle nicht vertrauenswürdig",
  migration_guide: "Migrationsleitfaden", release_notes: "Versionshinweise", configuration_changelog: "Konfigurationsänderungen",
  reference: "Referenz", specification: "Spezifikation",
};

// A state, outcome or role the catalog does not know is shown as the server sent it.
export function packageWord(locale: Locale, code: string): string {
  const words = code.replace(/_/g, " ");
  return text(locale, words, GERMAN_WORDS[code] ?? words);
}

const germanSources = (count: number, kind: string) => `${count} ${kind} ${count === 1 ? "Quelle" : "Quellen"}`;

export function readinessText(locale: Locale, pkg: KnowledgePackage): string {
  const count = (state: string) => pkg.documents.filter((document) => document.state === state).length;
  const accepted = count("accepted");
  const proposed = count("proposed");
  const other = pkg.documents.length - accepted - proposed - count("rejected") - count("ingested");
  const german = [accepted
    ? `${germanSources(accepted, "akzeptierte")} ${accepted === 1 ? "wird" : "werden"} bei der Freigabe aufgenommen.`
    : "Keine akzeptierte Quelle wartet auf die Aufnahme."];
  if (proposed) {
    german.push(`${germanSources(proposed, "vorgeschlagene")} ${proposed === 1 ? "bleibt" : "bleiben"} außen vor, bis Sie sie akzeptieren.`);
  }
  if (other) german.push(`${germanSources(other, "weitere")}: siehe Status im Katalog.`);
  return text(locale, packageReadiness(pkg).text, german.join(" "));
}

type Translate = (english: string, german: string) => string;

// The form that commissions research, for a new package and for further rounds.
function researchCopy(t: Translate) {
  return {
    title: t("Let an agent research a package", "Paket von einem Agenten recherchieren lassen"),
    topic: t("Topic (required)", "Thema (Pflichtfeld)"),
    topicMissing: t("Enter a topic.", "Geben Sie ein Thema ein."),
    topicExample: t("e.g. Spring Boot 3.5 to 4.0 upgrade, or OAuth 2.1 specification",
      "z. B. Upgrade von Spring Boot 3.5 auf 4.0 oder OAuth-2.1-Spezifikation"),
    product: t("Product (optional)", "Produkt (optional)"),
    versions: t("Versions, comma-separated (optional)", "Versionen, durch Komma getrennt (optional)"),
    submit: t("Research", "Recherchieren"),
    running: t("Researching…", "Recherche läuft…"),
    hint: t("The agent searches trusted sources and the vendor's own pages. Nothing is ingested until you approve. "
      + "Changing packages needs the admin or owner role in this Workspace.",
    "Der Agent durchsucht vertrauenswürdige Quellen und die Seiten des Herstellers. Ohne Ihre Freigabe wird nichts aufgenommen. "
      + "Änderungen an Paketen erfordern die Rolle Admin oder Owner in diesem Workspace."),
    more: t("Commission further research", "Weitere Recherche beauftragen"),
    moreSubmit: t("Research more", "Weiter recherchieren"),
    moreLabel: t("What to research further", "Was weiter recherchiert werden soll"),
    moreExample: t("e.g. also find the 4.1 release notes and the Actuator migration notes",
      "z. B. auch die Versionshinweise zu 4.1 und die Migrationshinweise zu Actuator suchen"),
  };
}

// The sources of one package: accepting, trusting, editing and adding them.
function catalogCopy(t: Translate) {
  return {
    title: (count: number) => t(`Catalog (${count})`, `Katalog (${count})`),
    caption: (title: string) => t(`Sources of ${title}`, `Quellen von ${title}`),
    empty: t("No sources yet. Research further or add one yourself.",
      "Noch keine Quellen. Recherchieren Sie weiter oder fügen Sie selbst eine hinzu."),
    acceptAll: (count: number) => t(`Accept all ${count} proposals`, `Alle ${count} Vorschläge akzeptieren`),
    accept: t("Accept", "Akzeptieren"), source: t("Source", "Quelle"), version: t("Version", "Version"),
    role: t("Role", "Rolle"), state: t("State", "Status"), actions: t("Actions", "Aktionen"),
    acceptOne: (title: string) => t(`Accept ${title}`, `${title} akzeptieren`),
    trustFirst: t("Trust the source first", "Vertrauen Sie zuerst der Quelle"),
    blocked: t("Blocked source", "Gesperrte Quelle"),
    blockedText: t(" — this document cannot be ingested.", " – dieses Dokument kann nicht aufgenommen werden."),
    newSource: t("New source", "Neue Quelle"),
    notTrusted: t("is not trusted yet", "ist noch nicht vertrauenswürdig"),
    trust: t("Trust source", "Quelle vertrauen"),
    edit: t("Edit", "Bearbeiten"), remove: t("Remove", "Entfernen"),
    editOne: (title: string) => t(`Edit ${title}`, `${title} bearbeiten`),
    removeOne: (title: string) => t(`Remove ${title}`, `${title} entfernen`),
    save: t("Save", "Speichern"), cancel: t("Cancel", "Abbrechen"), add: t("Add", "Hinzufügen"),
    addTitle: t("Add a source yourself", "Selbst eine Quelle hinzufügen"),
    address: t("Address", "Adresse"), entryTitle: t("Title", "Titel"), versionOptional: t("Version (optional)", "Version (optional)"),
  };
}

export function packagesCopy(locale: Locale) {
  const t: Translate = (english, german) => text(locale, english, german);
  return {
    loading: t("Loading packages…", "Pakete werden geladen…"),
    empty: t("No packages yet. Name a topic above to let an agent propose its sources.",
      "Noch keine Pakete. Nennen Sie oben ein Thema, damit ein Agent Quellen vorschlägt."),
    research: researchCopy(t),
    table: {
      caption: t("Knowledge packages, open reviews first", "Wissenspakete, offene Prüfungen zuerst"),
      package: t("Package", "Paket"), product: t("Product", "Produkt"), review: t("To review", "Zu prüfen"),
      sources: t("Sources", "Quellen"), state: t("State", "Status"), allStates: t("All states", "Alle Status"),
    },
    detail: {
      back: t("Back to packages", "Zurück zu den Paketen"),
      rounds: (count: number) => t(`${count} research round${count === 1 ? "" : "s"}`,
        `${count} ${count === 1 ? "Rechercherunde" : "Rechercherunden"}`),
      queries: (queries: string) => t(` · last queries: ${queries}`, ` · letzte Suchanfragen: ${queries}`),
      search: (outcomes: string) => t(` · search: ${outcomes}`, ` · Suche: ${outcomes}`),
      extract: t("then extract into the knowledge graph", "danach in den Wissensgraphen übernehmen"),
      approve: t("Approve & ingest accepted sources", "Akzeptierte Quellen freigeben und aufnehmen"),
      ingesting: t("Ingesting…", "Wird aufgenommen…"),
    },
    catalog: catalogCopy(t),
  };
}
