import { text as t, type Locale } from "../../../i18n/index";
import type { SettingChange } from "../settingChanges/ChangeSummary";
import type { CommandSafety, GateSettings, GuardRule, Lists, LlmRisk } from "./commandSafetyModel";
import { checkLabel } from "./commandSafetyText";

const scoreLabels = (locale: Locale): [keyof Omit<LlmRisk, "review_model">, string][] => [
  ["timeout_seconds", t(locale, "Timeout (seconds)", "Zeitlimit (Sekunden)")],
  ["review_threshold", t(locale, "Ask a person from score", "Eine Person fragen ab Punktzahl")],
  ["deny_threshold", t(locale, "Block from score", "Blockieren ab Punktzahl")],
];
const listLabels = (locale: Locale): [keyof Lists, string][] => [
  ["always_deny_patterns", t(locale, "Always blocked", "Immer blockiert")], ["commands", t(locale, "Allowed commands", "Erlaubte Befehle")],
  ["git", t(locale, "Allowed git", "Erlaubt: git")], ["kubectl", t(locale, "Allowed kubectl", "Erlaubt: kubectl")],
  ["operators", t(locale, "Risky shell operators", "Riskante Shell-Operatoren")],
];

const onOff = (enabled: boolean, locale: Locale) => (enabled ? t(locale, "On", "Ein") : t(locale, "Off", "Aus"));
const shown = (value: number, locale: Locale) => (Number.isFinite(value) ? String(value) : t(locale, "empty", "leer"));

function listChange(label: string, before: string[], after: string[], locale: Locale): SettingChange[] {
  const added = after.filter((item) => !before.includes(item)).join(", ");
  const removed = before.filter((item) => !after.includes(item)).join(", ");
  const parts = [added ? t(locale, `added ${added}`, `hinzugefügt: ${added}`) : "",
    removed ? t(locale, `removed ${removed}`, `entfernt: ${removed}`) : ""].filter(Boolean);
  return parts.length ? [{ label, before: "", after: parts.join("; ") }] : [];
}

/** Every value of the gate that differs between two settings, old beside new. */
export function gateChanges(before: GateSettings, after: GateSettings, locale: Locale = "en"): SettingChange[] {
  const checks = after.checks.flatMap((check) => {
    const old = before.checks.find((item) => item.key === check.key);
    return old && old.enabled !== check.enabled
      ? [{ label: checkLabel(check, locale), before: onOff(old.enabled, locale), after: onOff(check.enabled, locale) }] : [];
  });
  const scores = scoreLabels(locale).filter(([key]) => !Object.is(before.llm[key], after.llm[key]))
    .map(([key, label]) => ({ label, before: shown(before.llm[key], locale), after: shown(after.llm[key], locale) }));
  return [...checks, ...scores, ...listLabels(locale).flatMap(([key, label]) => listChange(label, before.lists[key], after.lists[key], locale))];
}

function ruleChanges(prefix: string, before: GuardRule[], after: GuardRule[], locale: Locale): SettingChange[] {
  return after.flatMap((rule) => {
    const old = before.find((item) => item.id === rule.id);
    return old && old.enabled !== rule.enabled
      ? [{ label: t(locale, `${prefix} “${rule.label}”`, `${prefix} „${rule.label}“`), before: onOff(old.enabled, locale), after: onOff(rule.enabled, locale) }] : [];
  });
}

/** The platform page's changes: the gate and the guard rules. */
export function commandSafetyChanges(before: CommandSafety, after: CommandSafety, locale: Locale = "en"): SettingChange[] {
  return [
    ...gateChanges(before, after, locale),
    ...ruleChanges(t(locale, "Guard rule", "Schutzregel"), before.guardRules, after.guardRules, locale),
    ...ruleChanges(t(locale, "Custom guard rule", "Eigene Schutzregel"), before.customGuardRules, after.customGuardRules, locale),
  ];
}
