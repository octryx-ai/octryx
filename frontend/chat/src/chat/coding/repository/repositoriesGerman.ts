import type { Locale } from "../../../i18n/index";

// German for the fixed words of Work › Repositories, keyed by the English text the presenters own. Repository,
// connection and branch names are data and stay as recorded.
const GERMAN: Readonly<Record<string, string>> = {
  Work: "Arbeit",
  Repositories: "Repositorys",
  repositories: "Repositorys",
  "No repository connected yet.": "Noch kein Repository verbunden.",
  "Add a repository for runs": "Repository für Läufe hinzufügen",
  "Add a Knowledge source": "Wissensquelle hinzufügen",
  "The repository could not be set up.": "Das Repository konnte nicht eingerichtet werden.",
  // The table.
  Repository: "Repository",
  From: "Herkunft",
  Access: "Zugriff",
  "Default branch": "Standard-Branch",
  "Coding setup": "Coding-Einrichtung",
  "Source sync": "Quellsynchronisierung",
  "from source": "aus der Quelle",
  "Not stored on the repository record; this is the branch its Knowledge source follows.":
    "Nicht im Repository-Eintrag gespeichert; diesem Branch folgt seine Wissensquelle.",
  "Not set up": "Nicht eingerichtet",
  "Edit the coding setup in Admin › Workspace › Repositories": "Coding-Einrichtung unter Admin › Workspace › Repositorys bearbeiten",
  Runs: "Läufe",
  "The latest workflow runs on this repository": "Die neusten Workflow-Läufe auf diesem Repository",
  "Set up for runs": "Für Läufe einrichten",
  "Adds this synced Knowledge source as a repository record that workflow runs can use":
    "Fügt diese synchronisierte Wissensquelle als Repository-Eintrag hinzu, den Workflow-Läufe nutzen können",
  // Origin and access of a row.
  "Knowledge source": "Wissensquelle",
  "A Knowledge repository source.": "Eine Repository-Quelle im Wissen.",
  "Created from a Knowledge git source.": "Aus einer Git-Wissensquelle erstellt.",
  Snapshot: "Snapshot",
  "A checkout a launcher uploaded as a local snapshot (Knowledge › Sources).":
    "Ein Checkout, den ein Launcher als lokalen Snapshot hochgeladen hat (Wissen › Quellen).",
  "A public Git repository, read without a connection.": "Ein öffentliches Git-Repository, das ohne Verbindung gelesen wird.",
  "Repository record": "Repository-Eintrag",
  "A repository record of this Workspace.": "Ein Repository-Eintrag dieses Workspace.",
  "Read only": "Nur lesen",
  "Read and write": "Lesen und schreiben",
  "Agents may create branches, push commits and open pull requests through the connection.":
    "Agenten dürfen über die Verbindung Branches erstellen, Commits pushen und Pull Requests öffnen.",
  "Agents may read the repository but not write to it through the connection.":
    "Agenten dürfen das Repository über die Verbindung lesen, aber nicht darin schreiben.",
  "An uploaded snapshot; agents do not reach the repository through it.":
    "Ein hochgeladener Snapshot; Agenten erreichen das Repository darüber nicht.",
  "Not read through a connection; no access mode applies.": "Wird nicht über eine Verbindung gelesen; es gilt kein Zugriffsmodus.",
  "Access mode unknown.": "Zugriffsmodus unbekannt.",
  "Not read through a Knowledge source.": "Wird nicht über eine Wissensquelle gelesen.",
  // Sync state of a source.
  "Sync failed: no Git access": "Synchronisierung fehlgeschlagen: kein Git-Zugriff",
  "Sync failed": "Synchronisierung fehlgeschlagen",
  Syncing: "Wird synchronisiert",
  "A sync of this Knowledge source is running.": "Eine Synchronisierung dieser Wissensquelle läuft.",
  "Empty repository — ready for a first commit": "Leeres Repository, bereit für den ersten Commit",
  "The repository exists but has no commits yet, so the sync found nothing to read. Push a first commit and sync again.":
    "Das Repository existiert, hat aber noch keine Commits; die Synchronisierung fand nichts zu lesen. Pushen Sie einen ersten Commit und synchronisieren Sie erneut.",
  Synced: "Synchronisiert",
  "Synced and searchable in Knowledge.": "Synchronisiert und im Wissen durchsuchbar.",
  "Waiting for upload": "Wartet auf Upload",
  "No snapshot has been uploaded yet; a launcher uploads the checkout.":
    "Es wurde noch kein Snapshot hochgeladen; ein Launcher lädt den Checkout hoch.",
  "Waiting for sync": "Wartet auf Synchronisierung",
  "The last sync ended without a commit; the repository can be set up for runs after a sync with a commit.":
    "Die letzte Synchronisierung endete ohne Commit; das Repository kann nach einer Synchronisierung mit Commit für Läufe eingerichtet werden.",
  "The Knowledge source has not synced a commit yet; the repository can be set up for runs after the first sync.":
    "Die Wissensquelle hat noch keinen Commit synchronisiert; das Repository kann nach der ersten Synchronisierung für Läufe eingerichtet werden.",
  // A repository's runs.
  Run: "Lauf",
  Status: "Status",
  Branch: "Branch",
  Started: "Gestartet",
  "API cost": "API-Kosten",
  runs: "Läufe",
  "No runs to show.": "Keine Läufe vorhanden.",
  "Try again": "Erneut versuchen",
  "No workflow run has used this repository yet.": "Noch kein Workflow-Lauf hat dieses Repository verwendet.",
  "This repository record no longer exists. Reload the page.": "Dieser Repository-Eintrag existiert nicht mehr. Laden Sie die Seite neu.",
  "The runs of this repository could not be loaded. Try again.":
    "Die Läufe dieses Repositorys konnten nicht geladen werden. Versuchen Sie es erneut.",
  "Needs you": "Wartet auf Sie",
  Paused: "Pausiert",
  Running: "Läuft",
  Stopped: "Gestoppt",
  Shipped: "Ausgeliefert",
  Done: "Erledigt",
  Failed: "Fehlgeschlagen",
  // Add a repository for runs.
  "Work · Repositories": "Arbeit · Repositorys",
  Cancel: "Abbrechen",
  "Adding…": "Wird hinzugefügt…",
  "Add repository": "Repository hinzufügen",
  "This Workspace has no code connection yet. An admin adds one in Admin › Connections and makes it available here.":
    "Dieser Workspace hat noch keine Code-Verbindung. Ein Admin fügt sie unter Admin › Verbindungen hinzu und gibt sie hier frei.",
  Connection: "Verbindung",
  "Repository (owner/name)": "Repository (Eigentümer/Name)",
  "Base branch": "Basis-Branch",
  "Check repository": "Repository prüfen",
  "Test command (optional)": "Testbefehl (optional)",
  "An app's .octryx/environment.json, when there is one, names its own commands.":
    "Falls eine App eine .octryx/environment.json hat, nennt diese ihre eigenen Befehle.",
  "What a run may do here": "Was ein Lauf hier darf",
  Read: "Lesen",
  "Clone and read the code.": "Den Code klonen und lesen.",
  "Create branches": "Branches erstellen",
  "A run works on its own branch.": "Ein Lauf arbeitet auf seinem eigenen Branch.",
  "Push commits": "Commits pushen",
  "A run pushes its changes to that branch.": "Ein Lauf pusht seine Änderungen auf diesen Branch.",
  "Open pull requests": "Pull Requests öffnen",
  "A run proposes its change for review.": "Ein Lauf schlägt seine Änderung zur Prüfung vor.",
  "Enter the repository as owner/name, e.g. demo-org/demo-shop.": "Geben Sie das Repository als Eigentümer/Name ein, z. B. demo-org/demo-shop.",
  "The repository is owner/name, e.g. demo-org/demo-shop.": "Das Repository hat die Form Eigentümer/Name, z. B. demo-org/demo-shop.",
  "Only a Workspace owner or an admin adds repositories.": "Nur Eigentümer oder Admins des Workspace können Repositorys hinzufügen.",
  "The request failed. Try again.": "Die Anfrage ist fehlgeschlagen. Versuchen Sie es erneut.",
  "Found. Its apps (.octryx/environment.json) are listed when the first run prepares the repository.":
    "Gefunden. Die Apps (.octryx/environment.json) werden aufgelistet, wenn der erste Lauf das Repository vorbereitet.",
  "Found. No .octryx/environment.json: the test command below is used.":
    "Gefunden. Keine .octryx/environment.json: Der Testbefehl unten wird verwendet.",
};

/** A fixed text of the Repositories page in the shown language; a text without a German version stays as it is. */
export function repoText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}

/** The coding setup summary: its parts ("build · test") are the server's, only the words around them are ours. */
export function setupLabel(locale: Locale, summary: string): string {
  return locale === "de" ? repoText(locale, summary).replace(/ missing$/, " fehlt") : summary;
}
