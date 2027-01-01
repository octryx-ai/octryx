import { text, type Locale } from "../../i18n/index";
import { isNativeSource, sourceLabel } from "./incident/workSourceModel";
import { automationReasons, itemTime } from "./WorkItemDetailText";
import { workStateKey } from "./workBoardColumns";
import { isClosedItem } from "./workItemClose";
import { workItemExceptions } from "./workItemExceptions";
import type { WorkItem } from "./workItemTypes";

type Pair = readonly [english: string, german: string];

const TO_START: Pair = ["Start a workflow for this item.", "Einen Workflow für diesen Vorgang starten."];
const WAITS_FOR_START: Pair = ["Waits for someone who may start a workflow.", "Wartet auf jemanden, der einen Workflow starten darf."];
const STARTS_HERE = new Set(["intake", "ready_for_development"]);

const BY_STATE: Record<string, Pair> = {
  clarification: ["Answer the open questions, then plan the change.", "Offene Fragen beantworten, dann die Änderung planen."],
  ready_for_plan: ["Create the change plan.", "Den Änderungsplan erstellen."],
  planning: ["Complete the change plan and send it for review.", "Den Änderungsplan fertigstellen und zur Prüfung geben."],
  plan_review: ["Review the change plan and decide on it.", "Den Änderungsplan prüfen und darüber entscheiden."],
  development: ["Follow the implementation until its checks run.", "Die Umsetzung verfolgen, bis die Prüfungen laufen."],
  validation: ["Check the validation results.", "Die Ergebnisse der Validierung prüfen."],
  review: ["Review the change in its pull request.", "Die Änderung im Pull Request prüfen."],
  changes_requested: ["Work in the requested changes.", "Die angeforderten Änderungen einarbeiten."],
  ready_to_merge: ["Merge the approved change.", "Die freigegebene Änderung mergen."],
  rejected: ["Decide whether to rework or close the item.", "Entscheiden, ob der Vorgang überarbeitet oder geschlossen wird."],
};

/** Follows the item's explicit state only; a state outside the shared vocabulary gets no advice rather than a guess. */
export function nextStepText(locale: Locale, item: WorkItem, canManage: boolean): string | null {
  const say = (pair: Pair) => text(locale, pair[0], pair[1]);
  if (isClosedItem(item)) return text(locale, "Nothing to do: the item is closed.", "Nichts zu tun: Der Vorgang ist geschlossen.");
  const exceptions = workItemExceptions(item).map((entry) => entry.key);
  if (exceptions.includes("sync")) {
    return text(locale, "Check the synchronisation with the source before moving the item.",
      "Vor dem Verschieben die Synchronisation mit der Quelle prüfen.");
  }
  if (exceptions.includes("blocked")) {
    const reasons = automationReasons(locale, item.automation_eligibility?.blocking_reasons).join(", ");
    return reasons
      ? text(locale, `Resolve what blocks the item: ${reasons}.`, `Blockierung auflösen: ${reasons}.`)
      : text(locale, "Resolve what blocks the item.", "Auflösen, was den Vorgang blockiert.");
  }
  const state = workStateKey(item.work_state);
  if (STARTS_HERE.has(state)) return say(canManage ? TO_START : WAITS_FOR_START);
  return BY_STATE[state] ? say(BY_STATE[state]) : null;
}

/** Where the item comes from and how fresh it is: each part only when the server reported it. */
export function provenanceText(locale: Locale, item: WorkItem): string {
  if (isNativeSource(item.source_type)) {
    return [text(locale, "Created in Octryx", "In Octryx erstellt"),
      item.updated_at ? text(locale, `changed ${itemTime(locale, item.updated_at)}`, `geändert am ${itemTime(locale, item.updated_at)}`) : "",
    ].filter(Boolean).join(" · ");
  }
  const source = sourceLabel(item.source_type);
  return [
    source === "Unknown source" ? text(locale, source, "Unbekannte Quelle") : source,
    item.source_instance,
    item.source_key,
    item.last_source_updated_at
      ? text(locale, `changed there ${itemTime(locale, item.last_source_updated_at)}`, `dort geändert am ${itemTime(locale, item.last_source_updated_at)}`)
      : "",
    item.synced_at ? text(locale, `synced ${itemTime(locale, item.synced_at)}`, `synchronisiert am ${itemTime(locale, item.synced_at)}`) : "",
  ].filter(Boolean).join(" · ");
}
