// German wording of the trends; English comes from trendViewModel.ts. Resolved names and keys are never translated.
import { formatLocaleNumber, type Locale } from "../../i18n/index";
import { changeText, subjectName, type MovedCustomer } from "./trendViewModel";

type Subject = Parameters<typeof subjectName>[0];

const SHORT_KEY = 6;

export function trendSubjectText(locale: Locale, subject: Subject): string {
  if (locale !== "de") return subjectName(subject);
  const short = subject.key.startsWith("p:") ? subject.key.slice(2, 2 + SHORT_KEY) : subject.key;
  if (subject.kind === "requester") return subject.label ? `${subject.label} (anfragende Person)` : `Eine anfragende Person (${short})`;
  if (subject.kind === "person") return subject.label || `Eine Person ohne aktuellen Vorgang (${short})`;
  return subject.label || `Ein Kunde (${short})`;
}

export function trendChangeText(locale: Locale, row: MovedCustomer): string {
  if (locale !== "de") return changeText(row);
  if (row.change === "fall") return `weniger Anfragen als im Vormonat (${row.now} gegenüber ${row.before})`;
  if (!row.before) return `${row.now} Anfragen, keine im Vormonat`;
  const factor = formatLocaleNumber(locale, row.now / row.before, { maximumFractionDigits: 1 });
  return `${factor}× die Anfragen des Vormonats (${row.now} gegenüber ${row.before})`;
}
