import type { Locale } from "../../i18n/index";

// German for the status, trust and classification codes the Engineering Knowledge views print. English shows the code
// itself, and so does German for a code that is not listed here.
const GERMAN: Readonly<Record<string, string>> = {
  // Pack, version, run and fact status.
  active: "aktiv",
  inactive: "inaktiv",
  draft: "Entwurf",
  draft_created: "Entwurf erstellt",
  pending: "ausstehend",
  pending_review: "Prüfung ausstehend",
  published: "veröffentlicht",
  passed: "bestanden",
  failed: "fehlgeschlagen",
  blocked: "blockiert",
  rejected: "abgelehnt",
  retracted: "zurückgezogen",
  expired: "abgelaufen",
  stale: "veraltet",
  valid: "gültig",
  running: "läuft",
  completed: "abgeschlossen",
  success: "erfolgreich",
  ready: "bereit",
  // Trust.
  silver: "Silber",
  official: "offiziell",
  verified: "verifiziert",
  untrusted: "nicht vertrauenswürdig",
  // Classification.
  public: "öffentlich",
  internal: "intern",
  confidential: "vertraulich",
  restricted: "eingeschränkt",
  secret: "geheim",
  // Federation.
  disabled: "deaktiviert",
  paused: "pausiert",
  retraction_received: "Rückzug erhalten",
  accepted: "angenommen",
  quarantined: "in Quarantäne",
  imported: "importiert",
  exported: "exportiert",
  manual: "manuell",
  polling: "Abfrage",
  webhook: "Webhook",
  exportable: "exportierbar",
  redacted: "geschwärzt",
  requires_review: "Prüfung nötig",
};

export function codeText(locale: Locale, code: string): string {
  return locale === "de" && Object.hasOwn(GERMAN, code) ? GERMAN[code] : code;
}
