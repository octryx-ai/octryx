import type { RuntimeOption } from "../../chatOptionTypes";
import { text, type Locale } from "../../i18n/index";

const AUTOMATIC_MODEL = /^auto(?:matic)?\s*·\s*(.+)$/i;
const AUTOMATIC_WORD = /^auto(?:matic)?(?=\s*(?:·|$))/i;
// What the server calls the automatic choice while no model is ready (runtime_options.py).
const AUTOMATIC_CHAIN = "Automatic fallback chain";

export type ModelSelection = {
  label: string;
  explanation: string;
  missing: boolean;
  /** False when the selected model is known to be unusable: no longer offered, or blocked. */
  usable: boolean;
};

const disabledReasonOf = (option: RuntimeOption) => option.disabledReason || option.disabled_reason || "";
const isAutomatic = (option: RuntimeOption | undefined) => Boolean(option && (!option.value || option.isAutomatic || option.is_automatic));
/** Label of the automatic choice: the platform's words are translated, the model's name behind them is not. */
export const automaticText = (label: string, locale: Locale) => text(locale, label,
  label === AUTOMATIC_CHAIN ? "Automatische Fallback-Kette" : label.replace(AUTOMATIC_WORD, "Automatisch"));

export const modelOptionDisabled = (option: RuntimeOption) => Boolean(option.disabled || disabledReasonOf(option));

export function modelOptionText(option: RuntimeOption, locale: Locale = "en"): string {
  const reason = disabledReasonOf(option);
  const label = isAutomatic(option) ? automaticText(option.label, locale) : option.label;
  return reason ? `${label} · ${reason}` : label;
}

function automaticSelection(option: RuntimeOption | undefined, pillLabel: string, locale: Locale): ModelSelection {
  const named = AUTOMATIC_MODEL.exec((option?.label ?? "").trim())?.[1];
  const model = named || option?.modelId || option?.model_id;
  return {
    label: automaticText(model && !named ? `${pillLabel} · ${model}` : pillLabel, locale),
    explanation: model
      ? text(locale, `Automatic: the platform selects the model. It currently uses ${model}.`,
        `Automatisch: Die Plattform wählt das Modell. Aktuell verwendet sie ${model}.`)
      : text(locale, "Automatic: the platform selects the model. Which one is not known before sending.",
        "Automatisch: Die Plattform wählt das Modell. Welches, ist vor dem Senden nicht bekannt."),
    missing: false,
    usable: true,
  };
}

// The effective model of Automatic is named only when the server's own option names it.
export function describeModelSelection({ selectedId, options, pillLabel, locale = "en" }: {
  selectedId: string;
  options: RuntimeOption[];
  pillLabel: string;
  locale?: Locale;
}): ModelSelection {
  const option = options.find((item) => item.value === selectedId);
  if (!selectedId || option?.isAutomatic || option?.is_automatic) return automaticSelection(option, pillLabel, locale);
  if (!option) {
    return options.length > 0
      ? {
          label: text(locale, "Unavailable model", "Modell nicht verfügbar"),
          explanation: text(locale, "The selected model is no longer offered here. Choose another one.",
            "Das ausgewählte Modell wird hier nicht mehr angeboten. Bitte ein anderes wählen."),
          missing: true,
          usable: false,
        }
      : {
          label: pillLabel,
          explanation: text(locale, "The available models are not loaded.", "Die verfügbaren Modelle sind nicht geladen."),
          missing: false,
          usable: true,
        };
  }
  const reason = disabledReasonOf(option);
  const disabled = modelOptionDisabled(option);
  return {
    label: pillLabel,
    explanation: disabled
      ? text(locale, `${option.label} is unavailable${reason ? `: ${reason}` : ""}. Choose another model.`,
        `${option.label} ist nicht verfügbar${reason ? `: ${reason}` : ""}. Bitte ein anderes Modell wählen.`)
      : text(locale, `${option.label} is selected for the next message.`,
        `${option.label} ist für die nächste Nachricht ausgewählt.`),
    missing: false,
    usable: !disabled,
  };
}
