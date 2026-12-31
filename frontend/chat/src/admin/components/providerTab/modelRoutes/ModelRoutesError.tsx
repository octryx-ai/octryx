import { text, useLocale, type Locale } from "../../../../i18n/index";

type Explained = { message: string; next: string };

// The fixed refusals of the bundled LiteLLM (backend provider_setup/bundled_routes.py) with what helps. Any other
// cause keeps the server's own words.
function explain(error: string, locale: Locale): Explained {
  const blocked = text(locale, "No model can be added until then.", "Bis dahin kann kein Modell hinzugefügt werden.");
  if (error.includes("is not registered yet")) {
    return {
      message: text(locale, error, "Der mitgelieferte LiteLLM-Anbieter ist noch nicht registriert; die Plattform muss neu gestartet werden."),
      next: `${text(locale,
        "The platform registers it when it starts, and this page cannot restart it. Ask the people who operate the platform to restart it, then try again.",
        "Die Plattform registriert ihn beim Start; von dieser Seite aus ist kein Neustart möglich. Bitten Sie den Betrieb der Plattform um einen Neustart und versuchen Sie es danach erneut.")} ${blocked}`,
    };
  }
  if (error.includes("LiteLLM does not answer")) {
    return {
      message: text(locale, error, "Das mitgelieferte LiteLLM antwortet nicht."),
      next: `${text(locale,
        "Try again in a moment. If it stays silent, ask the people who operate the platform to check the LiteLLM service.",
        "Versuchen Sie es gleich noch einmal. Bleibt die Antwort aus, bitten Sie den Betrieb der Plattform, den LiteLLM-Dienst zu prüfen.")} ${blocked}`,
    };
  }
  if (error.includes("is not part of this installation")) {
    return {
      message: text(locale, error, "Das mitgelieferte LiteLLM ist nicht Teil dieser Installation."),
      next: text(locale, "Connect an external LiteLLM gateway with Add provider instead.",
        "Verbinden Sie stattdessen über „Anbieter hinzufügen“ ein externes LiteLLM-Gateway."),
    };
  }
  return { message: error, next: blocked };
}

/** Why the models could not be listed, who can fix it, and a retry. `id` describes the unavailable "Add model". */
export function ModelRoutesError({ id, error, onRetry }: { id: string; error: string; onRetry: () => void }) {
  const locale = useLocale();
  const { message, next } = explain(error, locale);
  return (
    <div role="alert" data-testid="model-routes-error">
      <p className="admin-panel__form-error">{message}</p>
      <p className="admin-panel__hint" id={id}>{next}</p>
      <div className="admin-panel__form-actions">
        <button type="button" className="admin-panel__action-btn" onClick={onRetry} data-testid="model-routes-retry">
          {text(locale, "Try again", "Erneut versuchen")}
        </button>
      </div>
    </div>
  );
}
