import type { Locale } from "../../i18n/index";

// German for the fixed words the policy models own, keyed by their English text. Names, descriptions, sentences, Cedar
// and messages from the server are not listed here and are shown as sent.
const GERMAN: ReadonlyMap<string, string> = new Map([
  // Version states, sources, effects and the status of one policy.
  ["Draft", "Entwurf"], ["In review", "In Prüfung"], ["Published", "Veröffentlicht"], ["Retired", "Stillgelegt"],
  ["Builder", "Editor"], ["Hand-written", "Handgeschrieben"], ["Classification matrix", "Klassifizierungsmatrix"],
  ["Workspace policy", "Workspace-Richtlinie"], ["Platform", "Plattform"], ["Custom policy", "Eigene Richtlinie"],
  ["Allows", "Erlaubt"], ["Blocks", "Sperrt"], ["Masks", "Maskiert"], ["Routes", "Leitet weiter"], ["Masks · routes", "Maskiert · leitet weiter"],
  ["Generated", "Generiert"], ["new", "neu"], ["changed", "geändert"], ["removed", "entfernt"], ["unchanged", "unverändert"],
  ["New", "Neu"], ["Changed", "Geändert"], ["Removed", "Entfernt"],
  ["approved", "genehmigt"], ["pending", "ausstehend"], ["rejected", "abgelehnt"],
  // Shared actions and notes.
  ["Add", "Hinzufügen"], ["Back", "Zurück"], ["Cancel", "Abbrechen"], ["Close", "Schliessen"], ["Next", "Weiter"], ["Save to draft", "Im Entwurf speichern"],
  ["Loading the editor…", "Editor wird geladen…"], ["← Policies", "← Richtlinien"], ["Change note", "Änderungsnotiz"],
  ["The draft is in review and frozen.", "Der Entwurf wird geprüft und ist gesperrt."],
  ["Draft in review (frozen)", "Entwurf in Prüfung (gesperrt)"], ["Creates a new draft", "Erstellt einen neuen Entwurf"],
  // Builder steps.
  ["Basics", "Grundlagen"], ["Name it the way people will search for it; the @id follows the name.", "Wählen Sie einen Namen, nach dem man suchen würde; die @id folgt dem Namen."],
  ["Who", "Wer"], ["Everyone, or only members of roles, groups or named users.", "Alle oder nur Mitglieder von Rollen, Gruppen oder bestimmte Personen."],
  ["What", "Was"], ["The actions to block and, optionally, which connector, tool, model, command or path.", "Die zu sperrenden Aktionen und optional Konnektor, Tool, Modell, Befehl oder Pfad."],
  ["Content", "Inhalt"], ["What the content scan must find: detectors, and whether an unfinished scan counts too.", "Was die Inhaltsprüfung finden muss: Detektoren und ob auch eine unvollständige Prüfung zählt."],
  ["Where", "Wo"], ["All Workspaces, chosen ones, a classification or named connections.", "Alle oder ausgewählte Workspaces, eine Klassifizierung oder benannte Verbindungen."],
  ["Outcome", "Ergebnis"], ["Block, mask, or route the request to a model approved for this data.", "Anfrage sperren, maskieren oder an ein für diese Daten freigegebenes Modell weiterleiten."],
  ["Exceptions", "Ausnahmen"], ["When the block does not apply, e.g. a non-prod context.", "Wann die Sperre nicht gilt, z. B. in einem Kontext ausserhalb der Produktion."],
  ["Check & save", "Prüfen und speichern"], ["See what it would block, then save it into the draft.", "Prüfen Sie, was gesperrt würde, und speichern Sie dann im Entwurf."],
  // Who is blocked.
  ["Everyone", "Alle"], ["Every user and agent session", "Alle Benutzer und Agentensitzungen"], ["Roles", "Rollen"], ["Members of platform roles", "Mitglieder von Plattformrollen"],
  ["Groups", "Gruppen"], ["Members of identity groups", "Mitglieder von Identitätsgruppen"], ["Specific users", "Bestimmte Personen"], ["Named people", "Namentlich ausgewählte Personen"],
  // Why the builder cannot save yet.
  ["Pick at least one action.", "Wählen Sie mindestens eine Aktion."], ["Give the policy a name.", "Geben Sie der Richtlinie einen Namen."], ["Fix the problems below.", "Beheben Sie die unten genannten Probleme."],
  ["Tool results are masked or blocked at the source; routing applies to model requests.", "Tool-Ergebnisse werden an der Quelle maskiert oder gesperrt; Weiterleiten gilt nur für Modellanfragen."],
  // Detectors.
  ["high", "hoch"], ["medium", "mittel"], ["low", "niedrig"], ["None", "Keine"], ["Mod 10 check digit", "Prüfziffer Modulo 10"], ["ISO 7064 mod 97", "ISO 7064 Modulo 97"],
  ["Type token", "Typ-Platzhalter"], ["Keep last 4", "Letzte 4 behalten"], ["Full", "Vollständig"],
  ["last 4", "letzte 4"], ["type token", "Typ-Platzhalter"], ["country + last 4", "Land + letzte 4"], ["full", "vollständig"],
  ["Give the detector a name.", "Geben Sie dem Detektor einen Namen."],
  ["The id is custom.<lower-case letters, digits, _>.", "Die ID lautet custom.<Kleinbuchstaben, Ziffern, _>."],
  ["Another custom detector already has this id.", "Ein anderer eigener Detektor hat bereits diese ID."],
  ["Give the new category a name.", "Geben Sie der neuen Kategorie einen Namen."],
  ["A category with this id already exists; pick it instead.", "Eine Kategorie mit dieser ID gibt es bereits; wählen Sie diese aus."],
  ["Pick a category.", "Wählen Sie eine Kategorie."], ["Write a pattern.", "Geben Sie ein Muster ein."],
  ["The pattern is longer than 300 characters.", "Das Muster ist länger als 300 Zeichen."], ["At most 10 keywords.", "Höchstens 10 Schlüsselwörter."],
  // Engine status.
  ["Off", "Aus"], ["Shadow", "Beobachten"], ["Enforce", "Durchsetzen"], ["Cedar is not evaluated.", "Cedar wird nicht ausgewertet."],
  ["Evaluated and compared, never enforced.", "Wird ausgewertet und verglichen, aber nie durchgesetzt."], ["Cedar denials become the answer.", "Ablehnungen durch Cedar gelten."],
  ["Seat sessions", "Seat-Sitzungen"], ["Company model admission", "Zulassung von Firmenmodellen"], ["Reranker / remote embeddings", "Reranker / externe Embeddings"],
  ["Chat and MCP tool admission", "Zulassung von Chat- und MCP-Tools"], ["octryx-claude tool check", "Tool-Prüfung von octryx-claude"],
  ["Agrees", "Stimmt überein"], ["Disagrees", "Weicht ab"], ["Custom policy denies", "Eigene Richtlinie verweigert"], ["Error (denied)", "Fehler (verweigert)"],
  ["Switch to shadow first: enforcement needs a shadow period.", "Wechseln Sie zuerst zu „Beobachten“: Vor dem Durchsetzen ist eine Beobachtungsphase nötig."],
  ["The shadow period is not over yet.", "Die Beobachtungsphase ist noch nicht abgeschlossen."],
  ["Cedar disagreed with the existing checks during the shadow period.", "Cedar wich in der Beobachtungsphase von den bestehenden Prüfungen ab."],
  ["Cedar evaluations failed during the shadow period.", "In der Beobachtungsphase sind Cedar-Auswertungen fehlgeschlagen."],
  ["The published custom policies do not load.", "Die veröffentlichten eigenen Richtlinien lassen sich nicht laden."],
  ["The Cedar engine is not available on this server.", "Die Cedar-Engine ist auf diesem Server nicht verfügbar."],
  ["Recent decisions could not be written to the log yet; try again shortly.", "Neueste Entscheidungen konnten noch nicht protokolliert werden; versuchen Sie es in Kürze erneut."],
  ["Decision records were dropped (log buffer full) since shadow was selected; select shadow again to start a complete window.",
    "Seit Beginn der Beobachtung gingen Entscheidungseinträge verloren (Protokollpuffer voll); wählen Sie „Beobachten“ erneut, um ein vollständiges Zeitfenster zu starten."],
  // Readable policy ids.
  ["Workspace rule: commands that could not be parsed", "Workspace-Regel: nicht analysierbare Befehle"], ["Model policy: denied models", "Modellrichtlinie: gesperrte Modelle"],
  ["Model policy: allowed models", "Modellrichtlinie: erlaubte Modelle"], ["Model policy: all admitted models", "Modellrichtlinie: alle zugelassenen Modelle"],
  // Refusals.
  ["The policies do not validate; fix the marked lines.", "Die Richtlinien sind ungültig; korrigieren Sie die markierten Zeilen."],
  ["The policy text is too long (200,000 characters at most).", "Der Richtlinientext ist zu lang (höchstens 200 000 Zeichen)."],
  ["Templates (?principal / ?resource) are not supported.", "Vorlagen (?principal / ?resource) werden nicht unterstützt."],
  ["Only a draft can be changed.", "Nur ein Entwurf kann geändert werden."],
  ["Submit the draft for review first.", "Reichen Sie den Entwurf zuerst zur Prüfung ein."],
  ["Publishing needs the review approval.", "Zum Veröffentlichen muss die Prüfung genehmigt sein."],
  ["The review is not approved yet: another platform admin has to approve it.", "Die Prüfung ist noch nicht genehmigt: Ein anderer Plattform-Admin muss sie genehmigen."],
  ["The approval belongs to other content; submit again.", "Die Genehmigung gehört zu einem anderen Inhalt; reichen Sie erneut ein."],
  ["Four-eyes: the author or submitter cannot approve their own policy set (Settings → Governance → Approval rule).",
    "Vier-Augen-Prinzip: Wer den Richtliniensatz verfasst oder eingereicht hat, kann ihn nicht selbst genehmigen (Einstellungen → Governance → Genehmigungsregel)."],
  ["The approver must be a platform admin.", "Die Genehmigung muss durch einen Plattform-Admin erfolgen."],
  ["Saved test cases fail with this version; publishing is blocked.", "Gespeicherte Testfälle schlagen mit dieser Version fehl; Veröffentlichen ist gesperrt."],
  ["The published version is retired only through review: publish an empty draft.", "Die veröffentlichte Version lässt sich nur über eine Prüfung stilllegen: Veröffentlichen Sie einen leeren Entwurf."],
  ["Unknown mode.", "Unbekannter Modus."], ["Enforcement is not ready yet.", "Das Durchsetzen ist noch nicht bereit."], ["The review was already decided.", "Über die Prüfung wurde bereits entschieden."],
  ["Someone else changed the draft meanwhile. The page reloaded it: check the change and save again.",
    "Der Entwurf wurde inzwischen von jemand anderem geändert und neu geladen: Prüfen Sie die Änderung und speichern Sie erneut."],
  ["A draft already exists: edit the policy in that draft.", "Es gibt bereits einen Entwurf: Bearbeiten Sie die Richtlinie dort."],
  ["The draft is in review and frozen: withdraw it or wait for the review.", "Der Entwurf wird geprüft und ist gesperrt: Ziehen Sie ihn zurück oder warten Sie die Prüfung ab."],
  ["The page lost track of the draft version; reload and save again.", "Die Entwurfsversion ist nicht mehr bekannt; laden Sie die Seite neu und speichern Sie erneut."],
  ["A policy with this @id already exists; choose another name or @id.", "Eine Richtlinie mit dieser @id gibt es bereits; wählen Sie einen anderen Namen oder eine andere @id."],
  ["That policy is no longer in the draft.", "Diese Richtlinie ist nicht mehr im Entwurf."],
  ["The builder input is incomplete; fix the marked steps.", "Die Angaben im Editor sind unvollständig; korrigieren Sie die markierten Schritte."],
  ["Write exactly one Cedar policy with an @id.", "Schreiben Sie genau eine Cedar-Richtlinie mit einer @id."],
  ["The request was incomplete.", "Die Anfrage war unvollständig."], ["Platform admin role required.", "Die Rolle Plattform-Admin ist erforderlich."], ["The request failed.", "Die Anfrage ist fehlgeschlagen."],
]);

/** A fixed policy text in the shown language; a text without a German version stays as it is. */
export function policyText(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN.get(english) ?? english : english;
}
