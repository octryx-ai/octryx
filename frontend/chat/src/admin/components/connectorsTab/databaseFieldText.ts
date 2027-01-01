import { text as t, type Locale } from "../../../i18n/index";

export type DatabaseFieldText = { label: string; placeholder: string };

/** Labels and placeholders of a database connector's fields, shared by the add panel and the database's drawer. */
export function databaseFieldText(locale: Locale = "en") {
  return {
    host: { label: "Host", placeholder: "db.internal" },
    port: { label: "Port", placeholder: "5432" },
    database: { label: t(locale, "Database", "Datenbank"), placeholder: "app" },
    username: { label: t(locale, "Username", "Benutzername"), placeholder: "readonly_user" },
    password: { label: t(locale, "Password", "Passwort"), placeholder: t(locale, "Stored securely", "Wird sicher gespeichert") },
    dsn: {
      label: t(locale, "DSN override", "Abweichende DSN"),
      placeholder: t(locale, "Optional full SQLAlchemy URL", "Vollständige SQLAlchemy-URL (optional)"),
    },
    file_path: { label: t(locale, "File path", "Dateipfad"), placeholder: "/tmp/example.db" },
    driver: { label: t(locale, "Driver", "Treiber"), placeholder: t(locale, "Optional DB driver", "Datenbanktreiber (optional)") },
    description: {
      label: t(locale, "Description", "Beschreibung"),
      placeholder: t(locale, "Read-only reporting database", "Schreibgeschützte Datenbank für Berichte"),
    },
  } satisfies Record<string, DatabaseFieldText>;
}
