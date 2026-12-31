import { useState, type Dispatch, type SetStateAction } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { ChangeSummary, type SettingChange } from "../settingChanges/ChangeSummary";
import { saveOrder } from "./modelSelectionApi";
import {
  FALLBACK_CHOICES,
  addableModels,
  capabilityLabels,
  moveEntry,
  orderSubline,
  readSelectionPage,
  sameList,
  selectionErrorText,
} from "./modelSelectionContract";
import type { FallbackChoice, SelectionModel, SelectionPage } from "./modelSelectionContract";

export type Message = { error: boolean; text: string } | null;

// What a save did, or why it was refused.
export function SaveMessage({ message }: { message: Message }) {
  return message ? (
    <p className={message.error ? "admin-panel__error" : "admin-panel__success"} role={message.error ? "alert" : "status"}>
      {message.text}
    </p>
  ) : null;
}

/** Why an entry of the order cannot answer now, or an empty string. */
function entryProblem(model: SelectionModel, locale: Locale): string {
  if (!model.enabled) return text(locale, "Not enabled in the Model catalog", "Im Modellkatalog nicht aktiviert");
  return model.providerActive ? "" : text(locale, "Its provider is switched off", "Der Anbieter ist ausgeschaltet");
}

const whenModelFails = (locale: Locale) => text(locale, "When a model fails", "Wenn ein Modell ausfällt");

function orderChanges(page: SelectionPage, order: string[], fallback: FallbackChoice, nameOf: (key: string) => string, locale: Locale): SettingChange[] {
  const before = page.order.map((model) => model.key);
  const none = text(locale, "none", "keines");
  const title = (value: FallbackChoice) => {
    const choice = FALLBACK_CHOICES.find((item) => item.value === value);
    return choice ? text(locale, choice.title, choice.titleDe) : value;
  };
  const changes: SettingChange[] = [];
  if (before[0] !== order[0]) {
    changes.push({ label: text(locale, "Platform default", "Plattformstandard"),
      before: before.length ? nameOf(before[0]) : none, after: order.length ? nameOf(order[0]) : none });
  }
  if (!sameList(before.slice(1), order.slice(1))) {
    const names = (keys: string[]) => keys.map(nameOf).join(", ") || none;
    changes.push({ label: text(locale, "Then in this order", "Danach in dieser Reihenfolge"),
      before: names(before.slice(1)), after: names(order.slice(1)) });
  }
  if (fallback !== page.fallback) changes.push({ label: whenModelFails(locale), before: title(page.fallback), after: title(fallback) });
  return changes;
}

function OrderRow({ model, index, count, onMove, onRemove }: {
  model: SelectionModel; index: number; count: number;
  onMove: (step: -1 | 1) => void; onRemove: () => void;
}) {
  const locale = useLocale();
  const problem = entryProblem(model, locale);
  const name = model.displayName;
  return (
    <div className="model-order__row" data-testid={`order-row-${model.key}`}>
      <span className="model-order__n">{index + 1}</span>
      <div>
        <div className="model-catalog__name">
          {model.displayName}
          {index === 0 ? <span className="model-catalog__tag">{text(locale, " · platform default", " · Plattformstandard")}</span> : null}
        </div>
        <div className="model-catalog__sub">{orderSubline(model, locale)}</div>
        {problem ? <div className="overview-problems__mark">{problem}</div> : null}
      </div>
      <div className="model-catalog__chips">
        {capabilityLabels(model, locale).map((label) => (
          <span key={label} className="admin-policy-chip admin-policy-chip--secondary">{label}</span>
        ))}
      </div>
      <div className="model-catalog__row-group">
        <button type="button" className="admin-users__row-btn" title={text(locale, "Move up", "Nach oben")}
          aria-label={text(locale, `Move ${name} up`, `${name} nach oben verschieben`)}
          disabled={index === 0} onClick={() => onMove(-1)}>↑</button>
        <button type="button" className="admin-users__row-btn" title={text(locale, "Move down", "Nach unten")}
          aria-label={text(locale, `Move ${name} down`, `${name} nach unten verschieben`)}
          disabled={index === count - 1} onClick={() => onMove(1)}>↓</button>
        <button type="button" className="admin-users__row-btn" title={text(locale, "Remove from the order", "Aus der Reihenfolge entfernen")}
          aria-label={text(locale, `Remove ${name} from the order`, `${name} aus der Reihenfolge entfernen`)} disabled={count === 1} onClick={onRemove}>✕</button>
      </div>
    </div>
  );
}

// The models of the order, each with move and remove.
function OrderList({ order, known, setOrder }: {
  order: string[]; known: Map<string, SelectionModel>; setOrder: Dispatch<SetStateAction<string[]>>;
}) {
  return (
    <div className="model-order" data-testid="platform-order">
      {order.map((key, index) => {
        const model = known.get(key);
        return model ? (
          <OrderRow key={key} model={model} index={index} count={order.length}
            onMove={(step) => setOrder((current) => moveEntry(current, index, step))}
            onRemove={() => setOrder((current) => current.filter((item) => item !== key))} />
        ) : null;
      })}
    </div>
  );
}

// The platform order and what happens when a model fails. The message belongs to the page: a saved new order starts
// this form over, and the confirmation must outlive that.
export function PlatformOrder({ page, message, setMessage, onSaved }: {
  page: SelectionPage;
  message: Message;
  setMessage: (message: Message) => void;
  onSaved: (page: SelectionPage) => void;
}) {
  const locale = useLocale();
  const initial = page.order.map((model) => model.key);
  const [order, setOrder] = useState<string[]>(initial);
  const [fallback, setFallback] = useState<FallbackChoice>(page.fallback);
  const [adding, setAdding] = useState("");
  const [saving, setSaving] = useState(false);
  const known = new Map([...page.models, ...page.order].map((model) => [model.key, model]));
  const addable = addableModels(page, order);
  const changes = orderChanges(page, order, fallback, (key) => known.get(key)?.displayName ?? key, locale);

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      onSaved(readSelectionPage(await saveOrder(order, fallback)));
      setMessage({ error: false, text: text(locale, "Saved: platform order and fallback (only these two settings).",
        "Gespeichert: Plattformreihenfolge und Ausweichverhalten (nur diese beiden Einstellungen).") });
    } catch (failure) {
      setMessage({ error: true, text: selectionErrorText(failure, locale) });
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="admin-panel__stack">
      {order.length ? (
        <OrderList order={order} known={known} setOrder={setOrder} />
      ) : (
        <p className="model-catalog__warn" role="status">
          {text(locale, "No model is in the order, so nothing runs when nobody chose a model. Add an enabled model.",
            "Die Reihenfolge enthält kein Modell. Ohne ausgewähltes Modell wird daher nichts ausgeführt. Fügen Sie ein aktiviertes Modell hinzu.")}
        </p>
      )}
      {addable.length ? (
        <OrderAdd addable={addable} adding={adding} setAdding={setAdding}
          onAdd={() => { setOrder((current) => [...current, adding]); setAdding(""); }} />
      ) : null}
      <FallbackChoices fallback={fallback} setFallback={setFallback} />
      <ChangeSummary changes={changes} title={text(locale, "Changes not saved yet", "Noch nicht gespeicherte Änderungen")} testId="order-changes" />
      <SaveMessage message={message} />
      <div className="model-catalog__row-group">
        <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="order-save"
          disabled={saving || !changes.length || !order.length} onClick={() => void save()}>
          {saving ? text(locale, "Saving…", "Wird gespeichert…")
            : text(locale, "Save order and fallback", "Reihenfolge und Ausweichverhalten speichern")}
        </button>
      </div>
    </div>
  );
}

// Adds an enabled model that is not in the order yet to its end.
function OrderAdd({ addable, adding, setAdding, onAdd }: {
  addable: SelectionModel[]; adding: string; setAdding: (key: string) => void; onAdd: () => void;
}) {
  const locale = useLocale();
  return (
    <div className="model-catalog__row-group">
      <label className="admin-panel__field model-order__add">
        <span>{text(locale, "Add to the order", "Zur Reihenfolge hinzufügen")}</span>
        <select value={adding} onChange={(event) => setAdding(event.target.value)} data-testid="order-add-select">
          <option value="">{text(locale, "Choose an enabled model", "Aktiviertes Modell auswählen")}</option>
          {addable.map((model) => <option key={model.key} value={model.key}>{model.displayName} · {model.provider}</option>)}
        </select>
      </label>
      <button type="button" className="admin-panel__action-btn" disabled={!adding} data-testid="order-add"
        onClick={onAdd}>
        {text(locale, "Add", "Hinzufügen")}
      </button>
    </div>
  );
}

// What happens when a model fails: the next allowed model, or an error.
function FallbackChoices({ fallback, setFallback }: { fallback: FallbackChoice; setFallback: (choice: FallbackChoice) => void }) {
  const locale = useLocale();
  return (
    <>
      <div className="admin-panel__section-header"><span>{whenModelFails(locale)}</span></div>
      <div className="model-order__choices" role="radiogroup" aria-label={whenModelFails(locale)}>
        {FALLBACK_CHOICES.map((choice) => (
          <label key={choice.value} className="admin-option-card">
            <input type="radio" name="runtime-fallback" value={choice.value} checked={fallback === choice.value}
              onChange={() => setFallback(choice.value)} data-testid={`fallback-${choice.value}`} />
            <span className="admin-option-card__body">
              <span className="admin-option-card__title">{text(locale, choice.title, choice.titleDe)}</span>
              <span className="admin-option-card__desc">{text(locale, choice.help, choice.helpDe)}</span>
            </span>
          </label>
        ))}
      </div>
    </>
  );
}
