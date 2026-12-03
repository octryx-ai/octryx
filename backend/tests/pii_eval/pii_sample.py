"""The frozen PII sample: templates filled with synthetic values, every value labelled with its span."""

from __future__ import annotations

import argparse
import json
import random
import re
from pathlib import Path
from typing import Any

from .pii_values import SLOT_TYPES, value_makers

SAMPLE_PATH = Path(__file__).parent / "pii_sample.json"
SEED = 3003
FILLS_PER_TEMPLATE = 5
_SLOT = re.compile(r"\{([a-z]+)\d?\}")

TEMPLATES = {
    "de": (
        "Hallo {first}, bitte schick die unterschriebene Offerte bis Freitag an {email}.",
        "Kundin {person}, wohnhaft {address}, meldet einen Wasserschaden in der Küche.",
        "Neuer Mitarbeiter: {person}, geb. {dob}, Start am 1. Februar. Lohn auf {iban}.",
        "Rückruf erbeten: {person}, Tel. {phone}, wegen der offenen Rechnung.",
        "Bitte überweise die Spesen von {first} auf das Konto {iban} (Inhaber {person}).",
        "{person} hat heute angerufen und bittet um einen Termin. Erreichbar unter {phone}.",
        "Lieferadresse geändert: {person}, {address}. Bestätigung ging an {email}.",
        "Im Gespräch mit {person} wurde vereinbart, dass {first} die Präsentation übernimmt.",
        "Geburtsdatum der versicherten Person: {dob}. Name: {person}.",
        "Von: {email}\nBetreff: Konto gesperrt\nGuten Tag, hier ist {person}. Mein Login geht seit gestern nicht.",
        "Notfallkontakt für {first}: {person}, Handy {phone}.",
        "Die Mieterin {person} ({dob}) zieht per Ende Monat aus {address} aus.",
        "Ticket 4821: {person} kann sich nicht anmelden, bitte unter {phone} oder {email} melden.",
        "Gutschrift an {person}, IBAN {iban}, Betrag CHF 240.00.",
        "Notiz: {first} und {first2} prüfen bis Mittwoch die Zahlen von {person}.",
    ),
    "en": (
        "Hi {first}, please send the signed quote to {email} by Friday.",
        "Customer {person}, living at {address}, reported a leaking pipe in the kitchen.",
        "New hire: {person}, born {dob}, starts on 1 February. Salary goes to {iban}.",
        "Please call back {person} on {phone} about the open invoice.",
        "Refund the expenses of {first} to account {iban} (holder {person}).",
        "{person} called today and asked for an appointment. Phone: {phone}.",
        "Delivery address changed: {person}, {address}. Confirmation sent to {email}.",
        "In the call with {person} we agreed that {first} takes over the presentation.",
        "Date of birth of the insured person: {dob}. Name: {person}.",
        "From: {email}\nSubject: Account locked\nHello, this is {person}. My login has not worked since yesterday.",
        "Emergency contact for {first}: {person}, mobile {phone}.",
        "The tenant {person} ({dob}) moves out of {address} at the end of the month.",
        "Ticket 4821: {person} cannot sign in, reach them at {phone} or {email}.",
        "Credit note for {person}, IBAN {iban}, amount GBP 240.00.",
        "Meeting notes: {first} and {first2} review the figures from {person} by Wednesday.",
    ),
}

# Texts without personal data: dates, numbers, places, product and library names that a detector may mistake for PII.
NEGATIVES = {
    "de": (
        "Deployment um 03:14 UTC am 28.11.2026 fehlgeschlagen; Rollback auf v2.4.1 abgeschlossen.",
        "Der Build auf main ist grün, 1'204 Tests in 6 Minuten.",
        "SELECT name, email FROM kunden WHERE erstellt_am > '2025-01-01';",
        "Rechnungsbetrag CHF 1'240.50, zahlbar innert 30 Tagen nach dem 15.01.2026.",
        "Das Büro in Zürich zieht im März ins neue Gebäude.",
        "Die Cluster in Berlin und Frankfurt melden 99.95 % Verfügbarkeit.",
        "Bestellung 4471-2290 versandt, Sendungsnummer 9912 3456 7788.",
        "Wir migrieren von Jackson auf Gson für die JSON-Serialisierung.",
        "Port 8443 ist offen, das Zertifikat läuft am 2027-03-01 ab.",
        "Das Quartalsergebnis liegt 4.2 % über Budget.",
        "Version 3.8.0 des Modells wird ab Montag ausgerollt.",
        "def iban_gueltig(wert: str) -> bool: return len(wert) >= 15",
        "Die Retrospektive findet jeden zweiten Donnerstag um 14 Uhr statt.",
        "Artikelnummer 100-2045-77 ist ausverkauft, Nachlieferung in KW 6.",
        "Die Lizenz gilt für 250 Arbeitsplätze bis Ende 2027.",
        "Fehlercode 0x80070005: Zugriff verweigert beim Schreiben der Logdatei.",
        "Das Kafka-Topic orders.v2 hat 12 Partitionen und Replikationsfaktor 3.",
        "Die Schulung 'Sicher im Netz' dauert 90 Minuten.",
        "Der Zug nach Bern fährt um 07:32 ab Gleis 4.",
        "Budget 2027: 1.2 Mio. für Infrastruktur, 0.4 Mio. für Lizenzen.",
        "Merge-Request 512 wartet auf ein zweites Review.",
        "Das Spring-Boot-Upgrade auf 3.4 ist für Sprint 23 geplant.",
        "Temperatur im Serverraum: 22.5 °C, Luftfeuchtigkeit 41 %.",
        "Die Kundenzufriedenheit stieg von 7.9 auf 8.4 Punkte.",
        "Hotline-Öffnungszeiten: Montag bis Freitag, 8 bis 17 Uhr.",
    ),
    "en": (
        "Deployment failed at 03:14 UTC on 2026-11-28; rollback to v2.4.1 completed.",
        "The build on main is green, 1,204 tests in 6 minutes.",
        "SELECT name, email FROM customers WHERE created_at > '2025-01-01';",
        "Invoice total GBP 1,240.50, due 30 days after 15/01/2026.",
        "The London office moves into the new building in March.",
        "The Dublin and Frankfurt clusters report 99.95% availability.",
        "Order 4471-2290 shipped, tracking number 9912 3456 7788.",
        "We are moving from Jackson to Gson for JSON serialization.",
        "Port 8443 is open, the certificate expires on 2027-03-01.",
        "Quarterly results are 4.2% above budget.",
        "Version 3.8.0 of the model rolls out on Monday.",
        "def iban_valid(value: str) -> bool: return len(value) >= 15",
        "The retrospective takes place every other Thursday at 2 pm.",
        "Item 100-2045-77 is sold out, restock in week 6.",
        "The licence covers 250 seats until the end of 2027.",
        "Error code 0x80070005: access denied while writing the log file.",
        "The Kafka topic orders.v2 has 12 partitions and replication factor 3.",
        "The 'Safe online' training takes 90 minutes.",
        "The train to Manchester leaves at 07:32 from platform 4.",
        "Budget 2027: 1.2 million for infrastructure, 0.4 million for licences.",
        "Merge request 512 is waiting for a second review.",
        "The Spring Boot upgrade to 3.4 is planned for sprint 23.",
        "Server room temperature: 22.5 °C, humidity 41%.",
        "Customer satisfaction rose from 7.9 to 8.4 points.",
        "Hotline hours: Monday to Friday, 8 am to 5 pm.",
    ),
}


def _fill(template: str, makers: dict[str, Any], rng: random.Random) -> tuple[str, list[dict[str, Any]]]:
    text, spans, cursor = "", [], 0
    for match in _SLOT.finditer(template):
        text += template[cursor:match.start()]
        value = makers[match.group(1)](rng)
        spans.append({"type": SLOT_TYPES[match.group(1)], "start": len(text), "end": len(text) + len(value)})
        text += value
        cursor = match.end()
    return text + template[cursor:], spans


def build_sample(seed: int = SEED) -> dict[str, Any]:
    rng = random.Random(seed)
    texts: list[dict[str, Any]] = []
    for lang, templates in TEMPLATES.items():
        makers = value_makers(lang)
        for template in templates:
            for _ in range(FILLS_PER_TEMPLATE):
                text, spans = _fill(template, makers, rng)
                texts.append({"id": f"{lang}-{len(texts) + 1:03d}", "lang": lang, "text": text, "spans": spans})
        for text in NEGATIVES[lang]:
            texts.append({"id": f"{lang}-{len(texts) + 1:03d}", "lang": lang, "text": text, "spans": []})
    return {"version": 1, "seed": seed, "texts": texts}


def load_sample(path: Path = SAMPLE_PATH) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--write", action="store_true")
    args = parser.parse_args(argv)
    rendered = json.dumps(build_sample(), ensure_ascii=False, indent=1) + "\n"
    if args.write:
        SAMPLE_PATH.write_text(rendered, encoding="utf-8")
        return 0
    return 0 if SAMPLE_PATH.read_text(encoding="utf-8") == rendered else 1


if __name__ == "__main__":
    raise SystemExit(main())
