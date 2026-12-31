from __future__ import annotations

import re

_STATUS = re.compile(
    r"\b(?:ist|sind|wurde[n]?|war(?:en)?|hat|haben|sei|seien|(?:gilt|gelten|galt(?:en)?)\b[^.!?\n]{0,60}\bals)\b"
    r"[^.!?\n]{0,85}"
    r"\b(?:umgesetzt|ausgerollt|eingespielt|implementiert|behoben|installiert|aktiviert|deployed|angewendet|"
    r"eingeführt|eingerichtet|abgeschlossen|in (?:betrieb|produktion)|aktiv|live(?![-‑–]))\b"
    r"|\b(?:is|are|was|were|has been|have been|counts? as)\b[^.!?\n]{0,80}"
    r"\b(?:implemented|deployed|rolled out|fixed|installed|live(?![-‑–])|in production|enabled)\b"
    r"|\b(?:läuft|laufen) (?:bereits |jetzt |noch )?(?:auf allen|in produktion|produktiv|live)\b", re.I)
_SOURCE = re.compile(
    r"\b(?:laut|gemäß|gemäss|zufolge|meldet|gemeldet|berichtet|dokumentiert|beschreibt|vermerkt|"
    r"nicht als (?:umgesetzt|implementiert|ausgerollt|behoben) (?:belegt|bestätigt|nachgewiesen)|"
    r"not (?:documented|verified|confirmed) as (?:deployed|implemented|fixed)|"
    r"nach angaben|nicht (?:als )?(?:nachweislich|belegt|bestätigt|verifiziert)|unbestätigt|unverified|"
    r"according to|reportedly|reported|reports|documented|"
    r"not (?:as )?(?:verified|confirmed|independently|demonstrably|verifiably|provably)|"
    r"as (?:stated|recorded) in)\b", re.I)
_REPORTER = re.compile(
    r"\b(?:ticket|report|comment|incident|author|source|issue|kommentar|bericht|vorfall|meldung|quelle|eintrag)\w*\b"
    r"[^.!?\n]{0,60}\b(?:says?|states?|names?|lists?|cites?|describes?|attribut(?:es|ed)|blames?|suspects?|"
    r"considers?|identifies|nennt|führt|sieht|schreibt|beschreibt|vermutet|besagt|meldet)\b", re.I)

# Scope checks compare the answer with the passages read. Ambiguous source wording always excuses the answer.
_NEGATED = re.compile(r"\b(?:not|never|no|cannot|without|nicht|nie|kein\w*|ohne)\b|n['’]t\b", re.I)
_PLANNED = re.compile(
    r"\b(?:(?<!wie )geplant\w*|(?<!as )planned|plans?|plant|planen|soll(?:en|te|ten)?|(?:zu)?künftig\w*|später\w*|"
    r"will|to be|future|scheduled|upcoming|pending|proposed|vorgesehen|vorgeschlagen|wird|steht (?:noch )?aus|"
    r"can|could|may|might|would|kann|könnte[n]?|würde[n]?|once|if|before|until|sobald|wenn|falls|bevor|bis)\b", re.I)
_MANUAL = re.compile(r"\b(?:manuell\w*|manual(?:ly)?|von hand|by hand|händisch\w*)\b", re.I)
_PAST = re.compile(
    r"\b(?:wurde[n]?|worden|war(?:en)?|hat|haben|was|were|has|have|had|applied|executed|performed|ran|changed|"
    r"corrected|durchgeführt|ausgeführt|angepasst|korrigiert)\b", re.I)
_ROLLOUT = re.compile(r"\b(?:roll(?:ed|ing)?[ -]?out|ausroll\w*|ausgerollt|deploy(?:ed|ment))\b", re.I)
_ROLLED = re.compile(
    r"\b(?:ausgerollt|rolled[ -]out|deployed)\b|\b(?:roll-?out|ausrollung|deployment)\b[^.!?\n]{0,60}"
    r"\b(?:completed?|finished|abgeschlossen|erfolgt|durchgeführt)\b", re.I)
_CAUSE = r"(?:caus\w+|link|connection|ursach\w*|kausal\w*|zusammenhang\w*|wirkkette\w*)"
_UNPROVEN = re.compile(
    rf"\b{_CAUSE}\b[^.!?\n]{{0,80}}\b(?:not (?:\w+ )?(?:proven|confirmed|established|verified|clear)|unproven|"
    r"unconfirmed|unknown|unclear|suspected|nicht (?:\w+ )?(?:bewiesen|belegt|bestätigt|nachgewiesen|geklärt|"
    r"gesichert)|unbestätigt|unbewiesen|ungeklärt|unklar|unbekannt|vermutet)\b"
    r"|\b(?:no (?:proof|evidence)|unproven|unconfirmed|suspected|possible|presumed|mögliche\w*|vermutete\w*|"
    rf"kein\w* (?:beleg|nachweis)\w*)\b[^.!?\n]{{0,60}}\b{_CAUSE}\b", re.I)
_CONFIRMED = re.compile(
    rf"\b{_CAUSE}\b[^.!?\n]{{0,60}}\b(?:proven|confirmed|verified|bewiesen|bestätigt|nachgewiesen)\b"
    rf"|\b(?:proven|confirmed|bewiesene|bestätigte|nachgewiesene)\b[^.!?\n]{{0,20}}\b{_CAUSE}\b", re.I)
_CAUSAL = re.compile(
    r"\b(?:caused|led to|resulted in|(?:root )?cause (?:is|was)|verursachte?n?|führte[n]?\b[^.!?\n]{0,60}\bzu[rm]?|"
    r"lösten?\b[^.!?;\n]{0,90}\baus|ausgelöst (?:durch|von)|ursache (?:ist|war))\b", re.I)
_HEDGED = re.compile(
    r"\b(?:may|might|could|possibl[ey]|probably|likely|presumably|suspected|allegedly|vermutlich|möglicherweise|"
    r"wahrscheinlich|könnte[n]?|dürfte[n]?|angeblich|mutmaßlich|mutmasslich)\b", re.I)
_METRIC = re.compile(
    r"metri[ck]|mess(?:ung|wert|interv|punkt)|gemessen|measur|sampl|scrap|telemetr|abtast|kennzahl|monitoring", re.I)
_PROCESS = re.compile(
    r"pro[cz]ess|job|sync|import(?!an)|export|backup|\b(?:daten)?sicherung|verarbeitung|batch|repli[ck]a|"
    r"clean-?up|bereinig", re.I)
_CADENCE = re.compile(r"\b(?:every|each|alle|jede[nrs]?)\b|interval|takt|frequen", re.I)
_DURATION = re.compile(
    r"(?<![\w.,])(\d{1,5}(?:[.,]\d{1,3})?)[\s-]*(s|sek|sec|sekunden?|seconds?|min|minuten?|minütig\w*|minutes?|"
    r"h|std|stunden?|stündig\w*|hours?|tage?n?|tägig\w*|days?|wochen?|weeks?)(?!\w)", re.I)
_VALUE = re.compile(
    r"(?<![\w.,])(\d{1,12}(?:[.,]\d{1,6})?)\s*(%|percent|prozent|ms|milliseconds?|millisekunden?|[kmgt]i?b|"
    r"rows?|records?|entries|zeilen?|datensätzen?|einträgen?)(?!\w)", re.I)
_FIELD = re.compile(r"`([A-Za-z_][\w./-]{0,63})`|\b([A-Za-z][A-Za-z0-9]*(?:_[A-Za-z0-9]+)+)\b")
_ALL_FIELDS = re.compile(
    r"\b(?:all|every|each|alle[nr]?|jede[ns]?|sämtliche[nr]?)\s+(?:\w+\s+)?"
    r"(?:fields?|columns?|attributes?|feld(?:er|ern)?|spalten?|attribut\w*)\b", re.I)

_CONDITION = re.compile(r"\b(?:if|unless|without|otherwise|wenn|falls|ohne|sonst|andernfalls)\b", re.I)
_MODAL = re.compile(r"\b(?:would|could|might|würden?|könnten?|wären?|hätten?)\b", re.I)
_SHARED = re.compile(r"\b(?:every|all|each|alle[nr]?|jede[rsnm]?)\b.{0,80}\b(?:same|identical|gleichen?|"
                     r"dieselben|denselben|identisch\w*)\b", re.I)
_ACTION = re.compile(r"\b(?:edited|modified|changed|updated|geändert|bearbeitet|aktualisiert)\b", re.I)
_SINGLE = re.compile(r"\b(?:exactly one|only one|genau eine\w*|nur eine\w*)\b", re.I)
_LOCATION = re.compile(
    r"\b(?:exists?|resides?|located|present|liegen|liegt|existier(?:t|en)|befinden)\b.{0,80}"
    r"\b(?:only|exclusively|nur|ausschließlich|ausschliesslich) (?:in|on|at|an|am|auf|im|bei)\b", re.I)
_INFERENCE = re.compile(r"\b(?:inference|inferenz|ableitung|schlussfolgerung)\s*:", re.I)

# Statements about the limits of the evidence need no evidence key.
_GAP = re.compile(
    r"\b(?:unknown|unclear|undocumented|unverified|unconfirmed|unproven|remains? open|insufficient evidence|"
    r"not (?:\w+ )?(?:documented|verified|confirmed|found|proven|recorded|specified|stated|mentioned|established|"
    r"clear|known|explained)|"
    r"(?:no|missing|without) (?:\w+ ){0,2}(?:evidence|records?|documentation|information|data|proof|mention|"
    r"passages?|sources?|indication|reason|rationale|explanation|results?|matches|hits)|"
    r"(?:could not|couldn['’]t|cannot|can['’]t|unable to) (?:be )?(?:find|found|verify|verified|confirm|confirmed|"
    r"determine|determined|establish|established|tell|say)|"
    r"(?:does not|doesn['’]t|do not|don['’]t|did not|didn['’]t) (?:say|state|mention|specify|record|show|explain|"
    r"document|prove|establish|confirm|contain|know)|"
    r"unbekannt|unklar|ungeklärt|unbelegt|unbestätigt|unbewiesen|undokumentiert|bleibt offen|"
    r"nicht (?:\w+ )?(?:belegt|dokumentiert|bestätigt|nachgewiesen|verifiziert|gefunden|bekannt|angegeben|"
    r"beschrieben|erwähnt|ersichtlich|geklärt|nachweisbar|feststellbar)|"
    r"(?:kein\w*|ohne|fehlende\w*) (?:\w+ ){0,2}(?:beleg|nachweis|hinweis|angabe|information|dokumentation|"
    r"begründung|quelle|fundstelle|treffer|ergebnis|erklärung)\w*|"
    r"(?:lässt|lassen) sich (?:\w+ )?nicht)\b", re.I)
_WHETHER = re.compile(r"\b(?:whether|ob)\b", re.I)
_SEARCHED = re.compile(r"\b(?:searched|looked for|gesucht|durchsucht)\b", re.I)
_ADVICE = re.compile(r"\b(?:recommend\w*|suggest\w*|should|empfehl\w*|empfiehlt|sollte\w*)\b", re.I)
_CONTRAST = re.compile(r",?\s+(?:but|while|whereas|although|however|aber|während|obwohl|jedoch)\s+", re.I)
_REASONED = re.compile(
    r"\b(?:because|therefore|for this reason|as a result|due to|weil|daher|deshalb|aus diesem grund|aufgrund)\b", re.I)
_FIGURE = re.compile(
    r"\b\d{4}-\d{2}-\d{2}\b|\b\d{1,2}\.\d{1,2}\.\d{4}\b|\bv?\d+\.\d+\.\d+\b|\b\d+(?:[.,]\d+)?\s?[KMGT]i\b"
    r"|\b(?:is|was|to|ist|war|auf|beträgt)\s+\d", re.I)
