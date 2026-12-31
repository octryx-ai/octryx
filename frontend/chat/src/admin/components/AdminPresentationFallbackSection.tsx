import { useEffect, useState } from "react";
import { getLocale, text as t, useLocale, type Locale } from "../../i18n/index";
import { readJson } from "../../features/format/adminPanelHelpers";

import "./presentationFallback.css";

type TemplateState = {
  source: string;
  error_code?: string;
  profile_name?: string;
  template_file: string;
  fallback: { mode: "builtin_neutral" | "disabled"; available: boolean };
};
const endpoint = "/admin/chat/api/panel/office-presentation-fallback";

const neutralTemplate = (locale: Locale) => t(locale, "Neutral presentation template", "Neutrale Präsentationsvorlage");

const modeOptions = (locale: Locale) => [
  { value: "builtin_neutral", label: neutralTemplate(locale) },
  { value: "disabled", label: t(locale, "Require a corporate identity template", "Vorlage mit Erscheinungsbild verlangen") },
];

// Readable name for what a deck composed now is built from (backend
// presentation_fallback.describe_effective_presentation_template).
function effectiveTemplateLabel(value: TemplateState, locale: Locale): string {
  if (value.source === "corp_identity_profile") {
    const name = value.profile_name || t(locale, "default profile", "Standardprofil");
    return t(locale, `Corporate identity profile: ${name}`, `Erscheinungsbild-Profil: ${name}`);
  }
  if (value.source === "builtin_neutral_template") {
    return neutralTemplate(locale);
  }
  return t(locale, "Configuration required: upload a corporate identity template below or allow the neutral template.",
    "Einrichtung nötig: Laden Sie unten eine Vorlage mit Erscheinungsbild hoch oder erlauben Sie die neutrale Vorlage.");
}

// The stored fallback, the mode picked but not saved yet, and saving it.
function usePresentationFallback() {
  const [value, setValue] = useState<TemplateState | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [draftMode, setDraftMode] = useState<string | null>(null);
  const storedMode = value?.fallback.mode || "disabled";
  const selectedMode = draftMode ?? storedMode;
  useEffect(() => {
    let disposed = false;
    void readJson<TemplateState>(endpoint).then(
      (result) => {
        if (!disposed) setValue(result);
      },
      (failure: Error) => {
        if (!disposed) setError(failure.message);
      },
    );
    return () => {
      disposed = true;
    };
  }, []);
  const save = async (mode: string) => {
    setBusy(true);
    setError("");
    try {
      setValue(
        await readJson<TemplateState>(endpoint, {
          method: "PUT",
          body: JSON.stringify({ mode }),
        }),
      );
      setDraftMode(null);
    } catch (failure) {
      setError(
        failure instanceof Error
          ? failure.message
          : t(getLocale(), "Setting could not be saved.", "Die Einstellung konnte nicht gespeichert werden."),
      );
    } finally {
      setBusy(false);
    }
  };
  return { value, error, busy, storedMode, selectedMode, setDraftMode, save };
}

export function AdminPresentationFallbackSection() {
  const { value, error, busy, storedMode, selectedMode, setDraftMode, save } = usePresentationFallback();
  const locale = useLocale();
  return (
    <section className="admin-card presentation-fallback" aria-label={t(locale, "Presentation fallback", "Ersatzvorlage für Präsentationen")}>
      <h2>{t(locale, "Presentation template fallback", "Ersatzvorlage für Präsentationen")}</h2>
      <p className="admin-panel__hint">
        {t(locale, "Used for generated decks when no corporate identity profile is set as default.",
          "Wird für erzeugte Präsentationen verwendet, wenn kein Erscheinungsbild-Profil als Standard festgelegt ist.")}
      </p>
      <div className="presentation-fallback__row">
        <label className="presentation-fallback__field">
          <span>{t(locale, "Fallback template", "Ersatzvorlage")}</span>
          <select
            value={selectedMode}
            disabled={!value || busy}
            onChange={(event) => setDraftMode(event.target.value)}
          >
            {modeOptions(locale).map((option) => (
              <option key={option.value} value={option.value}>
                {option.label}
              </option>
            ))}
          </select>
        </label>
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={!value || busy || selectedMode === storedMode}
          onClick={() => void save(selectedMode)}
        >
          {busy ? t(locale, "Saving...", "Wird gespeichert…") : t(locale, "Save fallback", "Ersatzvorlage speichern")}
        </button>
      </div>
      {value ? (
        <p className="presentation-fallback__effective">
          {t(locale, "Effective template: ", "Wirksame Vorlage: ")}{effectiveTemplateLabel(value, locale)}
          {value.template_file ? (
            <span className="presentation-fallback__file">{value.template_file}</span>
          ) : null}
        </p>
      ) : null}
      {error ? (
        <p className="admin-panel__form-error" role="alert">
          {error}
        </p>
      ) : null}
    </section>
  );
}
