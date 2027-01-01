import { useEffect, useState } from "react";

import { text, useLocale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";

type Policy = "block" | "warn";
type Words = [english: string, german: string];
const PATH = "/api/v1/admin/runtime/unpriced-model-policy";
const OPTIONS: Array<[Policy, Words, Words]> = [
  ["block", ["Refuse the run", "Ausführung ablehnen"], [
    "While a cost cap is active, a platform-billed model without a price is refused before it is called, until its price is set in Runtime → Model catalog.",
    "Solange eine Kostengrenze gilt, wird ein über die Plattform abgerechnetes Modell ohne Preis vor dem Aufruf abgelehnt, bis sein Preis unter Laufzeit → Modellkatalog festgelegt ist."]],
  ["warn", ["Run and warn", "Ausführen und warnen"], [
    "The model runs; Observability shows its usage as unpriced. Cost caps cannot stop it, because its cost counts as $0.",
    "Das Modell läuft; die Beobachtung zeigt seinen Verbrauch als „ohne Preis“. Kostengrenzen können es nicht stoppen, weil seine Kosten als $0 zählen."]],
];

// A cost cap is estimated from the model's price, so it cannot stop an unpriced model.
export function UnpricedModelPolicyField() {
  const locale = useLocale();
  const [policy, setPolicy] = useState<Policy | null>(null);
  const [message, setMessage] = useState<Words | null>(null);
  const legend = text(locale, "Models without a price", "Modelle ohne Preis");

  useEffect(() => {
    let active = true;
    readJson<{ policy: Policy }>(PATH)
      .then((payload) => active && setPolicy(payload.policy))
      .catch(() => active && setMessage(["The setting could not be loaded.", "Die Einstellung konnte nicht geladen werden."]));
    return () => {
      active = false;
    };
  }, []);

  const save = async (next: Policy) => {
    setPolicy(next);
    try {
      const saved = await readJson<{ policy: Policy }>(PATH, { method: "PUT", body: JSON.stringify({ policy: next }) });
      setPolicy(saved.policy);
      setMessage(["Saved.", "Gespeichert."]);
    } catch (error) {
      setMessage(error instanceof Error ? [error.message, error.message]
        : ["The setting could not be saved.", "Die Einstellung konnte nicht gespeichert werden."]);
    }
  };

  return (
    <fieldset className="admin-panel__card" disabled={policy === null} data-testid="unpriced-model-policy">
      <legend className="admin-panel__section-header">{legend}</legend>
      <div role="radiogroup" aria-label={legend}>
        {OPTIONS.map(([value, title, help]) => (
          <label key={value} className="admin-option-card">
            <input type="radio" name="unpriced-model-policy" value={value} checked={policy === value}
              onChange={() => void save(value)} />
            <span className="admin-option-card__body">
              <span className="admin-option-card__title">{text(locale, ...title)}</span>
              <span className="admin-option-card__desc">{text(locale, ...help)}</span>
            </span>
          </label>
        ))}
      </div>
      {message ? <p className="admin-panel__hint" role="status">{text(locale, ...message)}</p> : null}
    </fieldset>
  );
}
