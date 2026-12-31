import type { Locale } from "../../i18n/index";

// German for the fixed words of "Sensitive content handling", keyed by the English text the models own. Names of
// content kinds, places and aliases come from the server and are shown as sent.
const GERMAN: Readonly<Record<string, string>> = {
  "Sensitive content handling": "Umgang mit sensiblen Inhalten",
  "Loading the sensitive content handling…": "Umgang mit sensiblen Inhalten wird geladen…",
  "The server's answer was not a content handling setting.": "Die Antwort des Servers war keine Einstellung für sensible Inhalte.",
  "What happens when a model call in this Workspace contains sensitive content.":
    "Was geschieht, wenn ein Modellaufruf in diesem Workspace sensible Inhalte enthält.",
  "Saved.": "Gespeichert.",
  "Saving…": "Wird gespeichert…",
  Save: "Speichern",
  // Actions.
  Refuse: "Ablehnen",
  Mask: "Maskieren",
  Reroute: "Umleiten",
  "Mask and reroute": "Maskieren und umleiten",
  "Allow (recorded)": "Zulassen (protokolliert)",
  "Not acted on": "Keine Aktion",
  "Send for review": "Zur Prüfung senden",
  Deny: "Verweigern",
  Withhold: "Zurückhalten",
  "Allow (recorded): the text goes to the model unchanged; the finding is recorded.":
    "Zulassen (protokolliert): Der Text geht unverändert an das Modell; der Fund wird protokolliert.",
  "Mask: the values are replaced with placeholders before the model sees them.":
    "Maskieren: Die Werte werden durch Platzhalter ersetzt, bevor das Modell sie sieht.",
  "Refuse: the request is stopped.": "Ablehnen: Die Anfrage wird gestoppt.",
  "Reroute: the request is sent to the Workspace's governance alias instead.":
    "Umleiten: Die Anfrage geht stattdessen an den Governance-Alias des Workspace.",
  "Mask and reroute: the values are masked and the request goes to the Workspace's governance alias.":
    "Maskieren und umleiten: Die Werte werden maskiert, und die Anfrage geht an den Governance-Alias des Workspace.",
  // The governance alias.
  "Governance alias": "Governance-Alias",
  "Reroute and Mask and reroute send the content to this one governed alias.":
    "„Umleiten“ und „Maskieren und umleiten“ senden den Inhalt an diesen einen gesteuerten Alias.",
  "No governance alias": "Kein Governance-Alias",
  "None set: no kind can be rerouted.": "Nicht festgelegt: Keine Inhaltsart kann umgeleitet werden.",
  "A governed alias must exist before content can be rerouted; ask a platform admin to set one up.":
    "Inhalte können erst umgeleitet werden, wenn es einen gesteuerten Alias gibt; bitten Sie einen Plattform-Admin, einen einzurichten.",
  "Rerouting sends the content to the Workspace's governance alias: set it above first.":
    "Beim Umleiten geht der Inhalt an den Governance-Alias des Workspace: Legen Sie ihn zuerst oben fest.",
  "Choose a governed alias from the list.": "Wählen Sie einen gesteuerten Alias aus der Liste.",
  // The table of content kinds.
  "Content kind": "Inhaltsart",
  "In effect": "Wirksam",
  "Shipped default": "Mitgelieferter Standard",
  Change: "Ändern",
  default: "Standard",
  "Choose an action.": "Wählen Sie eine Aktion.",
  "Always applied (not changeable)": "Immer angewendet (nicht änderbar)",
  // Where an action acts otherwise; the places follow after a colon.
  "Not acted on at every place: some places check only some kinds. There":
    "Nicht überall wirksam: Manche Stellen prüfen nur bestimmte Inhaltsarten. Dort",
  "At these places the content goes on unchanged; the action applies where it next reaches a model":
    "An diesen Stellen geht der Inhalt unverändert weiter; die Aktion greift, wo er das nächste Mal ein Modell erreicht",
  "Here the command is sent for review instead (a command cannot be masked)":
    "Hier wird der Befehl stattdessen zur Prüfung gesendet (ein Befehl kann nicht maskiert werden)",
  "Here the command is denied": "Hier wird der Befehl verweigert",
  "At these places this request is refused with content_route_unavailable instead":
    "An diesen Stellen wird die Anfrage stattdessen mit content_route_unavailable abgelehnt",
  "At these places the value is masked instead of rerouted": "An diesen Stellen wird der Wert maskiert statt umgeleitet",
  Elsewhere: "An anderen Stellen",
  // Who may change it, and refusals.
  "Only Workspace admins and owners (or platform admins) can change how sensitive content is handled here.":
    "Nur Admins und Eigentümer des Workspace (oder Plattform-Admins) können den Umgang mit sensiblen Inhalten hier ändern.",
  "Only Workspace admins and owners can change this.": "Nur Admins und Eigentümer des Workspace können dies ändern.",
  "This Workspace does not exist, or you are not a member of it.": "Dieser Workspace existiert nicht, oder Sie sind kein Mitglied.",
  "This content kind cannot be configured.": "Diese Inhaltsart kann nicht konfiguriert werden.",
  "This action cannot be chosen for this content kind.": "Diese Aktion kann für diese Inhaltsart nicht gewählt werden.",
  "The chosen alias is not a governed alias (any more); choose another one.":
    "Der gewählte Alias ist kein gesteuerter Alias (mehr); wählen Sie einen anderen.",
  "Kinds still reroute to the governance alias; set them to another action before clearing it.":
    "Einige Inhaltsarten werden noch an den Governance-Alias umgeleitet; legen Sie für sie eine andere Aktion fest, bevor Sie ihn entfernen.",
  "Someone else changed this setting at the same time, so yours was not saved. Reload the page and apply your change again.":
    "Jemand anderes hat diese Einstellung gleichzeitig geändert, daher wurde Ihre Änderung nicht gespeichert. Laden Sie die Seite neu und nehmen Sie die Änderung erneut vor.",
  "the request failed": "die Anfrage ist fehlgeschlagen",
  "the server's answer was not a content kind": "die Antwort des Servers war keine Inhaltsart",
  // Person names and places.
  German: "Deutsch",
  English: "Englisch",
  "Person names and places": "Personennamen und Orte",
  "Named-entity languages": "Sprachen für die Eigennamenerkennung",
  "Save languages": "Sprachen speichern",
  "Found by named-entity recognition in the languages chosen here; they act only once a language is chosen.":
    "Werden per Eigennamenerkennung in den hier gewählten Sprachen gefunden; sie wirken erst, wenn eine Sprache gewählt ist.",
  "Choose the languages for person names and places above first.": "Wählen Sie zuerst oben die Sprachen für Personennamen und Orte.",
  "Person names or places still act: set them to the default before choosing no language.":
    "Für Personennamen oder Orte ist noch eine Aktion aktiv: Setzen Sie sie auf den Standard, bevor Sie keine Sprache wählen.",
  "Person names or places still act: set them to the default first.":
    "Für Personennamen oder Orte ist noch eine Aktion aktiv: Setzen Sie sie zuerst auf den Standard.",
  "This language has no named-entity model on this instance (any more).":
    "Für diese Sprache gibt es auf dieser Instanz kein Modell zur Eigennamenerkennung (mehr).",
  "Each chosen language checks every platform model call and reply of this Workspace: about 40 ms per KB of text per language. A text too long or too slow to check in time is withheld, never sent unread. Coding agents' gateway calls and tool results are not checked for these kinds.":
    "Jede gewählte Sprache prüft alle Plattform-Modellaufrufe und -Antworten dieses Workspace: rund 40 ms pro KB Text und Sprache. Ein Text, der für eine rechtzeitige Prüfung zu lang oder zu langsam ist, wird zurückgehalten und nie ungeprüft gesendet. Gateway-Aufrufe von Coding-Agenten und Werkzeugergebnisse werden auf diese Inhaltsarten nicht geprüft.",
};

/** A fixed text of the content handling view in the shown language; a text without a German version stays as it is. */
export function handlingText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN[english] ?? english : english;
}
