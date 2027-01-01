import type { Locale } from "../i18n/index";

// Captions the message helpers build in English; they stay the React keys and are translated only when shown.
const GERMAN = new Map([
  ["Model request", "Modellanfrage"], ["Load model", "Modell laden"], ["Prompt eval", "Eingabe auswerten"],
  ["Generate answer", "Antwort erzeugen"], ["Total runtime", "Gesamtlaufzeit"],
  ["Input tokens", "Eingabe-Tokens"], ["Output tokens", "Ausgabe-Tokens"], ["Total tokens", "Tokens gesamt"],
  ["Cache read", "Cache gelesen"], ["Cache write", "Cache geschrieben"], ["Cache pricing", "Cache-Preise"],
  ["Request time", "Anfragedauer"], ["Tool total", "Tools gesamt"], ["Finished as", "Beendet als"],
  ["Working through the configured systems…", "Die eingerichteten Systeme werden abgefragt…"],
  ["Working through the configured systems...", "Die eingerichteten Systeme werden abgefragt…"],
]);

/** A known caption in the chosen language; anything else (a server's activity message) as given. */
export function messageCaption(locale: Locale, english: string): string {
  return locale === "de" ? GERMAN.get(english) ?? english : english;
}
