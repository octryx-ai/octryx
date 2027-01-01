import { useEffect, useState } from "react";

import { text, type Locale } from "../../i18n/index";
import { readJson } from "../../features/api/chatApiClient";
import { loopLimitBody, workItemLimitsPath } from "../../features/workflowRun/workflowRunRequests";
import { loadWorkItems } from "./workApi";
import { cascadeText, costError, limitsError } from "./WorkItemRunText";
import {
  budgetWithCost,
  cascades,
  childItems,
  childLimitsBody,
  costBudgetValue,
  limitsBody,
  limitsDraft,
  readItemLimits,
  type ItemLimits,
} from "./workItemLimitsModel";
import type { WorkItem } from "./workItemTypes";

export type Words = (locale: Locale) => string;
type LimitErrors = { loop?: Words; cost?: Words; save?: Words };

const putLimits = (id: string, body: unknown) =>
  readJson<unknown>(workItemLimitsPath(id), { method: "PUT", body: JSON.stringify(body) });

// The drafts of a work item's run limits, and saving them (the PUT replaces the item's limits).
export function useWorkItemLimits(item: WorkItem, onHasValue: (set: boolean) => void) {
  const [saved, setSaved] = useState<ItemLimits>({ loopLimit: null, budget: {} });
  const [loop, setLoop] = useState("");
  const [cost, setCost] = useState("");
  const [cascade, setCascade] = useState(false);
  const [busy, setBusy] = useState(false);
  const [errors, setErrors] = useState<LimitErrors>({});
  const [note, setNote] = useState<{ text: Words } | null>(null);

  useEffect(() => {
    let cancelled = false;
    void readJson<unknown>(workItemLimitsPath(item.id)).then((raw) => {
      if (cancelled) return;
      const limits = readItemLimits(raw);
      const draft = limitsDraft(limits);
      setSaved(limits);
      setLoop(draft.loop);
      setCost(draft.cost);
      onHasValue(Boolean(draft.loop || draft.cost));
    }).catch(() => undefined);
    return () => { cancelled = true; };
    // eslint-disable-next-line react-hooks/exhaustive-deps -- once per item
  }, [item.id]);

  async function save() {
    const loopBody = loopLimitBody(loop);
    const costValue = costBudgetValue(cost);
    setErrors(draftErrors(cost, "error" in loopBody ? loopBody.error : null, "error" in costValue ? costValue.error : null));
    setNote(null);
    if ("error" in loopBody || "error" in costValue) return;
    setBusy(true);
    try {
      const budget = budgetWithCost(saved.budget, costValue.value);
      setSaved(readItemLimits(await putLimits(item.id, limitsBody(loopBody.loop_limit ?? null, budget))));
      const words = cascade && cascades(item) ? await saveOnChildren(item, costValue.value) : savedText;
      setNote({ text: words });
    } catch (error) {
      setErrors({ save: (language) => limitsError(language, error) });
    } finally {
      setBusy(false);
    }
  }

  const changeLoop = (value: string) => { setLoop(value); setErrors({}); };
  const changeCost = (value: string) => { setCost(value); setErrors({}); };

  return { loop, changeLoop, cost, changeCost, cascade, setCascade, busy, errors, note, save };
}

function draftErrors(cost: string, loopProblem: string | null, costProblem: string | null): LimitErrors {
  return {
    loop: loopProblem ? (language) => text(language, loopProblem, "Eine ganze Zahl ab 1 eingeben.") : undefined,
    cost: costProblem ? (language) => costError(language, cost, costProblem) : undefined,
  };
}

const savedText: Words = (locale) => text(locale, "Saved. Runs started from now on use it, capped by the platform ceiling.",
  "Gespeichert. Ab jetzt gestartete Läufe verwenden es, begrenzt durch die Obergrenze der Plattform.");

/** The same cost budget on every child (each keeps its own loop limit and other budget keys). */
async function saveOnChildren(item: WorkItem, cost: number | null): Promise<Words> {
  const children = childItems(item, await loadWorkItems(1000, item.project_id ?? ""));
  const failed: string[] = [];
  for (const child of children) {
    try {
      const limits = readItemLimits(await readJson<unknown>(workItemLimitsPath(child.id)));
      await putLimits(child.id, childLimitsBody(limits, cost));
    } catch {
      failed.push(child.source_key || child.title);
    }
  }
  if (!children.length) {
    return (locale) => text(locale, "Saved. This item has no child items yet.",
      "Gespeichert. Dieser Vorgang hat noch keine untergeordneten Vorgänge.");
  }
  return (locale) => cascadeText(locale, children.length - failed.length, failed);
}
