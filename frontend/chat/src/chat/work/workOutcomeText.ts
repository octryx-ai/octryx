// German wording of the delivery outcomes; English comes from outcomeViewModel.ts. The numbers are the same recorded
// ones, and API dollars and seat use stay two numbers here too.
import { formatLocaleNumber, type Locale } from "../../i18n/index";
import { dollarsText, leadText, outcomeFacts, percentText, roundsText, type Outcome, type OutcomeFact } from "./outcomeViewModel";

const EMPTY = "—";
const oneDecimal = (value: number) => formatLocaleNumber("de", value, { maximumFractionDigits: 1 });

export function outcomeLeadText(locale: Locale, hours: number | null): string {
  if (locale !== "de" || hours === null) return leadText(hours);
  return hours < 48 ? `${oneDecimal(hours)} h` : `${oneDecimal(hours / 24)} Tage`;
}

function roundsTextDe(outcome: Outcome): string {
  const reviewed = roundsText({ ...outcome, unreviewed: 0 });
  return outcome.unreviewed ? `${reviewed} · ohne Prüfung: ${outcome.unreviewed}` : reviewed;
}

export function outcomeFactsText(locale: Locale, outcome: Outcome): OutcomeFact[] {
  if (locale !== "de") return outcomeFacts(outcome);
  return [
    { label: "Gemergte Änderungen", value: String(outcome.merged), detail: `letzte ${outcome.days} Tage` },
    { label: "Im ersten Durchgang", value: percentText(outcome.firstPassRate), detail: "gemergt ohne Rückgabe" },
    { label: "Prüfrunden", value: outcome.reviewRoundsAvg === null ? EMPTY : formatLocaleNumber("de", outcome.reviewRoundsAvg),
      detail: roundsTextDe(outcome) },
    { label: "Durchlaufzeit", value: outcomeLeadText(locale, outcome.leadHoursAvg), detail: "vom Vorgang bis zum Merge, im Durchschnitt" },
    { label: "Zurückgenommen", value: String(outcome.reverted), detail: `${percentText(outcome.revertRate)} der gemergten` },
    { label: "Kosten je gemergter Änderung", value: `API ${dollarsText(outcome.costApiPerMerged)}`,
      detail: `Seat-Nutzung zum Listenpreis ${dollarsText(outcome.costSeatPerMerged)}` },
    { label: "Erster Prüflauf grün", value: percentText(outcome.firstGreenRate),
      detail: outcome.firstChecks === 1 ? "von 1 ersten Prüflauf" : `von ${outcome.firstChecks} ersten Prüfläufen` },
  ];
}
