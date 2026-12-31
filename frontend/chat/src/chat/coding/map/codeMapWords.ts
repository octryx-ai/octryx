import { text, type Locale } from "../../../i18n/index";
import type { StatusTone } from "../../../layout/StatusLabel";
import type { EvidenceLevel } from "./codeMapModel";

type Pair = readonly [english: string, german: string];

const say = (locale: Locale, pair: Pair) => text(locale, pair[0], pair[1]);

// A code this page does not know is shown as it is, so nothing the service reports is hidden.
const lookup = (locale: Locale, words: Record<string, Pair>, code: string) =>
  (Object.hasOwn(words, code) ? say(locale, words[code]) : code);

const REPOSITORY_STATES: Record<string, Pair> = {
  ready: ["Indexed", "Indexiert"],
  stale: ["Index out of date", "Index veraltet"],
  indexing: ["Indexing", "Wird indexiert"],
  failed: ["Indexing failed", "Indexierung fehlgeschlagen"],
  not_indexed: ["Not indexed", "Nicht indexiert"],
};

const STATE_TONES: Record<string, StatusTone> = { stale: "attention", indexing: "info", failed: "problem" };

const LEVELS: Record<EvidenceLevel, Pair> = {
  verified: ["Verified in code", "Im Code belegt"],
  partial: ["Partly verified", "Teilweise belegt"],
  unknown: ["Evidence unknown", "Beleg unbekannt"],
  structure: ["Contains it only", "Enthält es nur"],
};

const LEVEL_TONES: Record<EvidenceLevel, StatusTone> = {
  verified: "success", partial: "attention", unknown: "neutral", structure: "neutral",
};

// Reads as "<dependent> <relation> <target>".
const RELATIONS: Record<string, Pair> = {
  updates_manifest: ["updates a named field in", "aktualisiert ein benanntes Feld in"],
  calls: ["calls", "ruft auf:"],
  imports: ["imports", "importiert"],
  references: ["references", "verweist auf"],
  routes_to: ["routes to", "leitet weiter an"],
  runtime_reference: ["uses at runtime", "nutzt zur Laufzeit"],
  consumes: ["consumes the API of", "nutzt die API von"],
  tested_by: ["is tested by", "wird getestet von"],
  defines: ["defines", "definiert"],
  contains: ["contains", "enthält"],
  alters: ["alters", "ändert"],
  indexes: ["indexes", "indexiert"],
  revision_pin: ["names a commit that changed", "nennt einen Commit mit Änderungen an"],
};

const TYPES: Record<string, Pair> = {
  file: ["File", "Datei"],
  symbol: ["Symbol", "Symbol"],
  class: ["Class", "Klasse"],
  interface: ["Interface", "Interface"],
  method: ["Method", "Methode"],
  constructor: ["Constructor", "Konstruktor"] as const,
  function: ["Function", "Funktion"],
  async_function: ["Async function", "Asynchrone Funktion"],
  field: ["Field", "Feld"],
  route: ["Route", "Route"],
  test: ["Test", "Test"],
  table: ["Table", "Tabelle"],
  view: ["View", "Sicht"],
  index: ["Index", "Index"],
  column: ["Column", "Spalte"],
};

const WARNINGS: Record<string, Pair> = {
  stale_graph: ["The index is older than the code.", "Der Index ist älter als der Code."],
  freshness_unknown: ["It is unknown whether the index is current.", "Es ist unbekannt, ob der Index aktuell ist."],
  parse_errors: ["Some files could not be parsed.", "Einige Dateien konnten nicht gelesen werden."],
  indexing_in_progress: ["A new index is being built.", "Ein neuer Index wird erstellt."],
  latest_index_failed: ["The latest indexing failed.", "Die letzte Indexierung ist fehlgeschlagen."],
  unresolved_references: ["Some references could not be resolved.", "Einige Verweise konnten nicht aufgelöst werden."],
  incomplete_resource_resolution: ["Some resource files are not fully resolved.", "Einige Ressourcendateien sind nicht vollständig aufgelöst."],
  unknown_revision: ["No commit was recorded for this index.", "Für diesen Index wurde kein Commit erfasst."],
  graph_not_indexed: ["This repository is not indexed.", "Dieses Repository ist nicht indexiert."],
  graph_indexing: ["The first index is being built.", "Der erste Index wird erstellt."],
  graph_failed: ["Indexing failed, no code graph is available.", "Indexierung fehlgeschlagen, kein Codegraph verfügbar."],
  repository_unavailable: ["A requested repository is not available.", "Ein angefragtes Repository ist nicht verfügbar."],
  nodes_omitted: ["Some code items were left out.", "Einige Code-Elemente wurden ausgelassen."],
  edges_omitted: ["Some dependencies were left out.", "Einige Abhängigkeiten wurden ausgelassen."],
  graph_rows_missing: ["The recorded code graph has no readable content.", "Der erfasste Codegraph hat keinen lesbaren Inhalt."],
  repository_limit: ["Not all repositories fit into one request.", "Nicht alle Repositories passen in eine Anfrage."],
  node_limit: ["The limit for code items was reached.", "Das Limit für Code-Elemente wurde erreicht."],
  edge_limit: ["The limit for dependencies was reached.", "Das Limit für Abhängigkeiten wurde erreicht."],
  depth_limit: ["Longer chains exist beyond the last step shown.", "Hinter dem letzten gezeigten Schritt gibt es längere Ketten."],
  seed_limit: ["Not every declaration of the file was used as a start.", "Nicht jede Deklaration der Datei wurde als Start verwendet."],
  test_limit: ["Not all linked tests are listed.", "Nicht alle verknüpften Tests sind aufgeführt."],
  missing_endpoint: ["A chain has a missing part.", "In einer Kette fehlt ein Teil."],
};

const CONTRACTS: Record<string, Pair> = {
  same_repository: ["Consumer and provider are the same repository.", "Nutzer und Anbieter sind dasselbe Repository."],
  snapshot_missing: ["One side is not in the selected scope or not indexed.", "Eine Seite fehlt in der Auswahl oder ist nicht indexiert."],
  revision_mismatch: ["The contract names another revision.", "Der Vertrag nennt eine andere Revision."],
  evidence_missing: ["No HTTP evidence at the declared place.", "Kein HTTP-Beleg an der angegebenen Stelle."],
  operation_mismatch: ["The evidence belongs to another operation.", "Der Beleg gehört zu einer anderen Operation."],
  method_mismatch: ["The evidence uses another HTTP method.", "Der Beleg nutzt eine andere HTTP-Methode."],
  path_incomplete: ["The source does not show the complete path.", "Der Quelltext zeigt nicht den vollständigen Pfad."],
  route_mismatch: ["The evidence uses another path.", "Der Beleg nutzt einen anderen Pfad."],
  ambiguous: ["More than one endpoint matches.", "Mehr als ein Endpunkt passt."],
  duplicate_declaration: ["The contract is declared twice.", "Der Vertrag ist doppelt angegeben."],
  invalid_declaration: ["The contract declaration is not valid.", "Die Vertragsangabe ist ungültig."],
  declaration_limit: ["Not all declared contracts were read.", "Nicht alle angegebenen Verträge wurden gelesen."],
  invalid_evidence: ["Some HTTP evidence could not be read.", "Einige HTTP-Belege konnten nicht gelesen werden."],
};

const TEST_REASONS: Record<string, Pair> = {
  manifest_check: ["Suggested check: verify the pipeline still updates the intended field on a copy of the manifest.",
    "Prüfvorschlag: An einer Kopie prüfen, ob die Pipeline weiterhin das richtige Feld im Manifest aktualisiert."],
  tested_by: ["Linked to the code by the index", "Vom Index mit dem Code verknüpft"],
  test_node: ["A test that depends on the start", "Ein Test, der vom Start abhängt"],
  test_path: ["Lies in a test file, by its path", "Liegt laut Pfad in einer Testdatei"],
};

type StatusWords = { label: Pair; hint: Pair; tone: StatusTone };

const STATUSES: Record<string, StatusWords> = {
  ready: { tone: "success", label: ["Complete for the indexed code", "Vollständig für den indexierten Code"],
    hint: ["Covers static dependencies only, not behaviour at runtime.", "Umfasst nur statische Abhängigkeiten, nicht das Verhalten zur Laufzeit."] },
  partial: { tone: "attention", label: ["Partial result", "Teilergebnis"],
    hint: ["Parts of the code are missing or uncertain. More places may be affected.", "Teile des Codes fehlen oder sind unsicher. Weitere Stellen können betroffen sein."] },
  truncated: { tone: "attention", label: ["Limit reached", "Limit erreicht"],
    hint: ["More places may be affected than shown.", "Es können mehr Stellen betroffen sein als gezeigt."] },
  no_repositories: { tone: "neutral", label: ["No repository available", "Kein Repository verfügbar"],
    hint: ["None of the chosen repositories can be read.", "Keines der gewählten Repositories kann gelesen werden."] },
  graph_not_indexed: { tone: "attention", label: ["Not indexed", "Nicht indexiert"],
    hint: ["The start repository has no code graph yet, so its impact is unknown.", "Das Start-Repository hat noch keinen Codegraph, die Auswirkung ist daher unbekannt."] },
  repository_unavailable: { tone: "problem", label: ["Repository not available", "Repository nicht verfügbar"],
    hint: ["The start repository is not in the readable scope.", "Das Start-Repository gehört nicht zum lesbaren Bereich."] },
  revision_mismatch: { tone: "attention", label: ["The code graph has changed", "Der Codegraph hat sich geändert"],
    hint: ["A newer revision was indexed. Reload the code map and search again.", "Eine neuere Revision wurde indexiert. Laden Sie die Codekarte neu und suchen Sie erneut."] },
  node_not_found: { tone: "neutral", label: ["No exact match", "Kein exakter Treffer"],
    hint: ["Check the spelling, the start repository and what you search for.", "Prüfen Sie Schreibweise, Start-Repository und Suchart."] },
  needs_clarification: { tone: "attention", label: ["Several matches", "Mehrere Treffer"],
    hint: ["Choose the one you mean.", "Wählen Sie den gemeinten Treffer."] },
  node_not_loaded: { tone: "attention", label: ["Match could not be loaded", "Treffer konnte nicht geladen werden"],
    hint: ["The graph may have been replaced. Reload the code map and search again.", "Der Graph wurde möglicherweise ersetzt. Laden Sie die Codekarte neu und suchen Sie erneut."] },
};

export function statusWords(locale: Locale, status: string): { label: string; hint: string; tone: StatusTone } {
  if (!Object.hasOwn(STATUSES, status)) {
    return { label: status, tone: "neutral", hint: text(locale, "This status is not known here. Treat the impact as unknown.",
      "Dieser Status ist hier nicht bekannt. Behandeln Sie die Auswirkung als unbekannt.") };
  }
  const { label, hint, tone } = STATUSES[status];
  return { label: say(locale, label), hint: say(locale, hint), tone };
}

export const repositoryStateWord = (locale: Locale, state: string) => lookup(locale, REPOSITORY_STATES, state);
export const repositoryStateTone = (state: string): StatusTone => STATE_TONES[state] ?? "neutral";
export const levelWord = (locale: Locale, level: EvidenceLevel) => say(locale, LEVELS[level]);
export const levelTone = (level: EvidenceLevel) => LEVEL_TONES[level];
export const typeWord = (locale: Locale, type: string) => lookup(locale, TYPES, type);
export const warningWord = (locale: Locale, code: string) => lookup(locale, WARNINGS, code);
export const contractWord = (locale: Locale, code: string) => lookup(locale, CONTRACTS, code);
export const testReasonWord = (locale: Locale, reason: string) => lookup(locale, TEST_REASONS, reason);

export const relationWord = (locale: Locale, relation: string) => (Object.hasOwn(RELATIONS, relation)
  ? say(locale, RELATIONS[relation])
  : text(locale, `depends on (${relation})`, `hängt ab von (${relation})`));

export function distanceWord(locale: Locale, distance: number): string {
  return distance === 1 ? text(locale, "Directly affected", "Direkt betroffen")
    : text(locale, `${distance} steps away`, `${distance} Schritte entfernt`);
}
