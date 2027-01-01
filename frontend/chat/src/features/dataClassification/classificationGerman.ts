import type { Locale } from "../../i18n/index";

// German for the fixed sentences of the "Seats & data classification" card, keyed by the English text the models own.
// Level names and descriptions come from the server and are shown as sent.
const GERMAN: Readonly<Record<string, string>> = {
  // The card.
  "Seats & data classification": "Seats & Datenklassifizierung",
  "See this Workspace's policy": "Richtlinie dieses Workspace ansehen",
  "What each level allows (classification policy)": "Was jede Stufe erlaubt (Klassifizierungsrichtlinie)",
  Classification: "Klassifizierung",
  "No classification (clear it)": "Keine Klassifizierung (entfernen)",
  "Not set": "Nicht festgelegt",
  "Not set (cleared on purpose)": "Nicht festgelegt (bewusst entfernt)",
  "Set for this Workspace": "Für diesen Workspace festgelegt",
  allowed: "erlaubt",
  "not allowed": "nicht erlaubt",
  "needs configuration": "Konfiguration nötig",
  "The server did not state what this level allows.": "Der Server hat nicht angegeben, was diese Stufe erlaubt.",
  "Saving…": "Wird gespeichert…",
  "Save classification": "Klassifizierung speichern",
  "Read-only: Workspace admins and owners can change the classification.":
    "Schreibgeschützt: Workspace-Admins und -Eigentümer können die Klassifizierung ändern.",
  "Loading the data classification…": "Datenklassifizierung wird geladen…",
  "Allow Claude subscription (seat) sessions": "Sitzungen mit Claude-Abonnement (Seat) erlauben",
  "The seat setting could not be loaded.": "Die Seat-Einstellung konnte nicht geladen werden.",
  "The Codex seat setting could not be loaded.": "Die Codex-Seat-Einstellung konnte nicht geladen werden.",
  "The server's answer listed no classification levels.": "Die Antwort des Servers enthielt keine Klassifizierungsstufen.",
  "Not set keeps this Workspace unclassified on purpose: the Instance default will not fill it in.":
    "„Nicht festgelegt“ lässt diesen Workspace bewusst ohne Klassifizierung: Der Instanzstandard füllt sie nicht aus.",
  "Not set: Knowledge search runs without the reranker and remote embeddings, and Claude subscription (seat) sessions are refused, until a classification is set.":
    "Nicht festgelegt: Bis eine Klassifizierung gesetzt ist, läuft die Wissenssuche ohne Reranker und externe Embeddings, und Sitzungen mit Claude-Abonnement (Seat) werden abgelehnt.",
  "What this means here": "Was das hier bedeutet",
  "What this would mean after saving": "Was das nach dem Speichern bedeuten würde",
  // Effect lines.
  "Reranker for Knowledge search": "Reranker für die Wissenssuche:",
  "Embeddings for Knowledge": "Embeddings für Wissen:",
  "Remote embeddings for Knowledge": "Externe Embeddings für Wissen:",
  "Claude subscription (seat) sessions": "Sitzungen mit Claude-Abonnement (Seat):",
  "Governed models through the gateway": "Gesteuerte Modelle über das Gateway:",
  "computed locally": "lokal berechnet",
  "nothing is sent out": "es wird nichts nach aussen gesendet",
  "no gateway model is approved for this level": "für diese Stufe ist kein Gateway-Modell freigegeben",
  "the reranker needs configuration on this instance": "der Reranker muss auf dieser Instanz konfiguriert werden",
  "no reranker is configured on this instance": "auf dieser Instanz ist kein Reranker konfiguriert",
  "no embedding space is configured on this instance": "auf dieser Instanz ist kein Embedding-Raum konfiguriert",
  "embeddings are computed locally, nothing is sent out": "Embeddings werden lokal berechnet, es wird nichts nach aussen gesendet",
  "the classification policy forbids it for this level": "die Klassifizierungsrichtlinie verbietet es für diese Stufe",
  // Why the reranker is held back (knowledgeSearchPresenter).
  "no reranker is configured for this instance; an instance operator can set one up":
    "für diese Instanz ist kein Reranker konfiguriert; der Instanzbetrieb kann einen einrichten",
  "the configured reranker is not known; an instance operator corrects the reranker setting":
    "der konfigurierte Reranker ist unbekannt; der Instanzbetrieb korrigiert die Einstellung",
  "no AWS region is set for the reranker on this instance; an instance operator sets it":
    "für den Reranker ist auf dieser Instanz keine AWS-Region festgelegt; der Instanzbetrieb legt sie fest",
  "this instance cannot reach the reranker; an instance operator completes its installation":
    "diese Instanz erreicht den Reranker nicht; der Instanzbetrieb vervollständigt die Installation",
  "this Workspace has no data classification; a Workspace admin sets it, or an instance operator sets an Instance default":
    "dieser Workspace hat keine Datenklassifizierung; ein Workspace-Admin legt sie fest, oder der Instanzbetrieb setzt einen Instanzstandard",
  "this Workspace's data classification is not recognised; a Workspace admin corrects it":
    "die Datenklassifizierung dieses Workspace wird nicht erkannt; ein Workspace-Admin korrigiert sie",
  "this Workspace's data classification is more sensitive than the reranker may receive; only a Workspace admin changing the classification, or an instance operator providing a reranker allowed for it, changes this":
    "die Datenklassifizierung dieses Workspace ist sensibler, als der Reranker empfangen darf; das ändert nur ein Workspace-Admin mit einer anderen Klassifizierung oder der Instanzbetrieb mit einem dafür zugelassenen Reranker",
  // Why seat sessions are refused.
  "they are not allowed here": "sie sind hier nicht erlaubt",
  "this Workspace does not allow them": "dieser Workspace erlaubt sie nicht",
  "this Workspace does not allow Codex with a ChatGPT subscription": "dieser Workspace erlaubt Codex mit einem ChatGPT-Abonnement nicht",
  "this Workspace's policy requires governed routing": "die Richtlinie dieses Workspace verlangt gesteuertes Routing",
  "the data classification is too sensitive for them": "die Datenklassifizierung ist dafür zu sensibel",
  "no data classification is set": "es ist keine Datenklassifizierung festgelegt",
  "the classification policy requires governed routing for this level":
    "die Klassifizierungsrichtlinie verlangt für diese Stufe gesteuertes Routing",
  "the agent gateway policy of this Workspace is invalid": "die Agenten-Gateway-Richtlinie dieses Workspace ist ungültig",
  // Seat switches.
  "Default: allowed for public and internal data; from confidential up, an admin must allow it.":
    "Standard: erlaubt für öffentliche und interne Daten; ab vertraulich muss ein Admin es erlauben.",
  "Allowed by default (public/internal data)": "Standardmässig erlaubt (öffentliche/interne Daten)",
  "Not allowed by default": "Standardmässig nicht erlaubt",
  Allowed: "Erlaubt",
  "Not allowed": "Nicht erlaubt",
  Unknown: "Unbekannt",
  "Codex with your own ChatGPT subscription": "Codex mit eigenem ChatGPT-Abonnement",
  "People use their own ChatGPT subscription. Traffic goes through the Octryx gateway, logged and counted.":
    "Personen verwenden ihr eigenes ChatGPT-Abonnement. Der Datenverkehr läuft protokolliert und gezählt über das Octryx-Gateway.",
  "The same classification rules apply as for the Claude seat. No company models.":
    "Es gelten dieselben Klassifizierungsregeln wie für den Claude-Seat. Keine Firmenmodelle.",
  "Codex is not an allowed coding engine in this Workspace, so Codex seat sessions are refused until a Workspace admin allows it under Coding tools & devices › Coding engine.":
    "Codex ist in diesem Workspace keine erlaubte Coding-Engine. Codex-Seat-Sitzungen werden abgelehnt, bis ein Workspace-Admin sie unter Coding-Werkzeuge & Geräte › Coding-Engine erlaubt.",
  "Seat sessions are allowed here.": "Seat-Sitzungen sind hier erlaubt.",
  "Seat sessions are no longer allowed here.": "Seat-Sitzungen sind hier nicht mehr erlaubt.",
  "Codex with a ChatGPT subscription is allowed here.": "Codex mit einem ChatGPT-Abonnement ist hier erlaubt.",
  "Codex with a ChatGPT subscription is no longer allowed here.": "Codex mit einem ChatGPT-Abonnement ist hier nicht mehr erlaubt.",
  "Saved for this Workspace.": "Für diesen Workspace gespeichert.",
  // Seat policy settings.
  "Only company models through the gateway": "Nur Firmenmodelle über das Gateway",
  "When on, no subscription session runs here, Claude or Codex, whatever the two switches above say. Agents use only the Workspace's company models through the gateway.":
    "Wenn aktiv, läuft hier keine Abonnement-Sitzung, weder Claude noch Codex, unabhängig von den beiden Schaltern oben. Agenten verwenden nur die Firmenmodelle des Workspace über das Gateway.",
  "Models a Claude seat session may use": "Modelle, die eine Claude-Seat-Sitzung verwenden darf",
  "A Claude seat session may call only these model ids; the gateway refuses any other. The Codex seat has its own list.":
    "Eine Claude-Seat-Sitzung darf nur diese Modell-IDs aufrufen; das Gateway lehnt alle anderen ab. Der Codex-Seat hat eine eigene Liste.",
  "Seat sessions may also call company models": "Seat-Sitzungen dürfen auch Firmenmodelle aufrufen",
  "A Claude seat session may also call the Workspace's company models, billed to the Workspace budget and under the governed checks.":
    "Eine Claude-Seat-Sitzung darf auch die Firmenmodelle des Workspace aufrufen, zulasten des Workspace-Budgets und mit den gesteuerten Prüfungen.",
  "You can tighten these seat settings. Only a platform admin can loosen them: allow seat sessions, add seat models, allow company models in seat sessions, or turn off \"Only company models\".":
    "Sie können diese Seat-Einstellungen verschärfen. Nur ein Plattform-Admin kann sie lockern: Seat-Sitzungen erlauben, Seat-Modelle hinzufügen, Firmenmodelle in Seat-Sitzungen erlauben oder „Nur Firmenmodelle“ ausschalten.",
  On: "Ein",
  "Off (default)": "Aus (Standard)",
  Default: "Standard",
  Custom: "Angepasst",
  "The model list could not be loaded.": "Die Modellliste konnte nicht geladen werden.",
  "Model id, e.g. claude-haiku-5": "Modell-ID, z. B. claude-haiku-5",
  "Only company models run here now.": "Hier laufen jetzt nur noch Firmenmodelle.",
  "Subscription sessions follow the two seat switches again.": "Abonnement-Sitzungen folgen wieder den beiden Seat-Schaltern.",
  "Seat sessions may also call company models.": "Seat-Sitzungen dürfen auch Firmenmodelle aufrufen.",
  "Seat sessions use only their subscription models.": "Seat-Sitzungen verwenden nur die Modelle ihres Abonnements.",
  "The model list is saved.": "Die Modellliste ist gespeichert.",
  // Model lists.
  "Enter a model id.": "Geben Sie eine Modell-ID ein.",
  "A model id has only letters, digits and . _ : - [ ] (no spaces).":
    "Eine Modell-ID enthält nur Buchstaben, Ziffern und . _ : - [ ] (keine Leerzeichen).",
  "This model is already in the list.": "Dieses Modell ist bereits in der Liste.",
  "The list keeps at least one model.": "Mindestens ein Modell bleibt in der Liste.",
  Remove: "Entfernen",
  "Model id to add": "Hinzuzufügende Modell-ID",
  "Add model": "Modell hinzufügen",
  "Models a Codex seat session may use": "Modelle, die eine Codex-Seat-Sitzung verwenden darf",
  "By default Codex picks any of its models. Restrict it to a list and the gateway refuses every other Codex model.":
    "Standardmässig wählt Codex unter allen eigenen Modellen. Mit einer Liste lehnt das Gateway alle anderen Codex-Modelle ab.",
  "All Codex models (default)": "Alle Codex-Modelle (Standard)",
  "The Codex model list could not be loaded.": "Die Codex-Modellliste konnte nicht geladen werden.",
  "Restrict to a list": "Auf eine Liste beschränken",
  "Codex model id, e.g. gpt-5.5": "Codex-Modell-ID, z. B. gpt-5.5",
  Cancel: "Abbrechen",
  "Allow all Codex models": "Alle Codex-Modelle erlauben",
  "Codex seat sessions may use every Codex model again.": "Codex-Seat-Sitzungen dürfen wieder jedes Codex-Modell verwenden.",
  "The Codex model list is saved.": "Die Codex-Modellliste ist gespeichert.",
  // Refused reads and saves; `what` names the changed setting (accusative).
  "the classification": "die Klassifizierung",
  "the seat setting": "die Seat-Einstellung",
  "the Codex seat setting": "die Codex-Seat-Einstellung",
  "the company-models-only setting": "die Einstellung „Nur Firmenmodelle“",
  "the seat model list": "die Seat-Modellliste",
  "the company models setting for seat sessions": "die Firmenmodell-Einstellung für Seat-Sitzungen",
  "the Codex model list": "die Codex-Modellliste",
  "the Claude seat": "den Claude-Seat",
  "the Codex seat": "den Codex-Seat",
  "\"Only company models through the gateway\"": "„Nur Firmenmodelle über das Gateway“",
  "\"Seat sessions may also call company models\"": "„Seat-Sitzungen dürfen auch Firmenmodelle aufrufen“",
  "the request failed": "die Anfrage ist fehlgeschlagen",
  "the change was refused": "die Änderung wurde abgelehnt",
  "No data classification is shown: this server does not offer it yet, or you are not a member of this Workspace.":
    "Es wird keine Datenklassifizierung angezeigt: Dieser Server bietet sie noch nicht an, oder Sie sind kein Mitglied dieses Workspace.",
  "Only members of this Workspace can see its data classification.":
    "Nur Mitglieder dieses Workspace können seine Datenklassifizierung sehen.",
  "the server does not know this level; reload the page": "der Server kennt diese Stufe nicht; laden Sie die Seite neu",
  "the server does not know this seat setting": "der Server kennt diese Seat-Einstellung nicht",
  "the stored agent gateway policy of this Workspace is invalid; a platform admin must fix it first":
    "die gespeicherte Agenten-Gateway-Richtlinie dieses Workspace ist ungültig; ein Plattform-Admin muss sie zuerst korrigieren",
  "only a platform admin can change this": "nur ein Plattform-Admin kann das ändern",
  "the value must be on or off": "der Wert muss ein oder aus sein",
  "only one setting can be saved at a time": "es kann jeweils nur eine Einstellung gespeichert werden",
  "the server does not know this setting": "der Server kennt diese Einstellung nicht",
};

/** A fixed sentence of the card in the shown language; a text without a German version stays as it is. */
export function cardText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
