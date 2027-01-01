import { text } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { BindingsOverview, KnowledgeBinding } from "../../../features/workspaceKnowledge/workspaceKnowledgeTypes";
import { bindNote, EFFECTIVE_LABEL, inertReason, inertRemedy, isClassificationReason } from "./bindingModel";
import type { BindingDirection } from "./bindingModel";

// `error` decides the tone; the text is built when shown, so it follows a language change.
export type BindingMessage = { error: boolean; text: (locale: Locale) => string };

const GERMAN_EFFECTIVE: Record<KnowledgeBinding["effective"], string> = {
  active: "aktiv", inert: "wirkungslos: wird nicht gelesen", revoked: "widerrufen",
};

const GERMAN_ABOVE_READER: Record<BindingDirection, string> = {
  reads_from: "die Datenklassifizierung der Quelle liegt jetzt über der dieses Workspace",
  read_by: "die Datenklassifizierung dieses Workspace liegt jetzt über der des lesenden Workspace",
};

function germanReason(binding: KnowledgeBinding, direction: BindingDirection): string {
  const code = binding.inert_reason;
  if (!code) return "der Server hat keinen Grund genannt";
  if (code === "classification_above_reader") return GERMAN_ABOVE_READER[direction];
  if (code === "classification_unresolved") return "ein Workspace hat keine Datenklassifizierung";
  if (code === "beyond_binding_limit") return "die Höchstzahl an Bindungen ist überschritten";
  return code.replace(/_/g, " ");
}

function germanRemedy(binding: KnowledgeBinding): string {
  if (isClassificationReason(binding)) return "Prüfen Sie die Datenklassifizierung beider Workspaces.";
  if (binding.inert_reason === "beyond_binding_limit") return "Widerrufen Sie eine Bindung, die nicht mehr gebraucht wird.";
  return "Bitten Sie den Plattformbetrieb um Prüfung.";
}

export const effectiveText = (locale: Locale, state: KnowledgeBinding["effective"]) => text(locale, EFFECTIVE_LABEL[state], GERMAN_EFFECTIVE[state]);
export const reasonText = (locale: Locale, binding: KnowledgeBinding, direction: BindingDirection) =>
  text(locale, inertReason(binding, direction), germanReason(binding, direction));
export const remedyText = (locale: Locale, binding: KnowledgeBinding) => text(locale, inertRemedy(binding), germanRemedy(binding));

export function boundMessage(overview: BindingsOverview, sourceId: string): BindingMessage {
  const english = bindNote(overview, sourceId);
  const created = overview.reads_from.find((binding) => binding.workspace_id === sourceId && binding.state === "active");
  const german = english.error && created
    ? `Gebunden, aber wirkungslos: ${germanReason(created, "reads_from")}. Das Wissen wird nicht gelesen. ${germanRemedy(created)}`
    : "Gebunden. Suche, Änderungen und Code-Auswirkungen lesen jetzt auch diesen Workspace.";
  return { error: english.error, text: (locale) => text(locale, english.text, german) };
}

export const revokedMessage = (name: string): BindingMessage => ({
  error: false, text: (locale) => text(locale, `Revoked the binding with ${name}.`, `Die Bindung mit ${name} wurde widerrufen.`),
});

export function bindingsCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    loading: t("Loading…", "Wird geladen…"),
    add: t("Read another Workspace", "Weiteren Workspace lesen"),
    rights: t("Only a Workspace admin or owner can add or revoke bindings.",
      "Nur Admins oder Owner des Workspace können Bindungen hinzufügen oder widerrufen."),
    readsFrom: (count: number) => t(`This Workspace reads from (${count})`, `Dieser Workspace liest von (${count})`),
    readsFromCaption: t("Workspaces this Workspace reads from", "Workspaces, von denen dieser Workspace liest"),
    readsFromEmpty: t("This Workspace reads only its own knowledge.", "Dieser Workspace liest nur sein eigenes Wissen."),
    readBy: (count: number) => t(`Read by (${count})`, `Gelesen von (${count})`),
    readByCaption: t("Workspaces that read this Workspace", "Workspaces, die diesen Workspace lesen"),
    readByEmpty: t("No other Workspace reads this one.", "Kein anderer Workspace liest diesen."),
    ineffective: (count: number) => (count === 1 ? t("1 binding is not in effect", "1 Bindung ist wirkungslos")
      : t(`${count} bindings are not in effect`, `${count} Bindungen sind wirkungslos`)),
    open: (label: string) => t(`Open ${label}`, `${label} öffnen`),
    form: {
      section: t("Binding", "Bindung"),
      source: t("Source Workspace", "Quell-Workspace"),
      choose: t("Choose a Workspace…", "Workspace auswählen…"),
      products: t("Products (optional)", "Produkte (optional)"),
      productsExample: t("e.g. spring-boot", "z. B. spring-boot"),
      reason: t("Reason (optional)", "Begründung (optional)"),
      none: t("Every other Workspace available to you is already bound.", "Alle anderen für Sie verfügbaren Workspaces sind bereits gebunden."),
      cancel: t("Cancel", "Abbrechen"),
      submit: t("Bind", "Binden"),
    },
    table: {
      workspace: t("Workspace", "Workspace"), products: t("Products", "Produkte"), state: t("State", "Status"),
      reason: t("Reason", "Begründung"), actions: t("Actions", "Aktionen"), all: t("All", "Alle"),
      revoke: t("Revoke", "Widerrufen"),
      revokeOne: (name: string) => t(`Revoke the binding with ${name}`, `Bindung mit ${name} widerrufen`),
    },
  };
}
