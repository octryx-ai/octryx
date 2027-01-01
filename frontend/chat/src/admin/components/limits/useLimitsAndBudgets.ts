// The limits page's state: the stored limits and their drafts, the overview (overrides, environment limits, budgets),
// the open overrides list and budget, and the save of the limits only.
import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";

import { useLocale, type Locale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";
import { draftsFromSettings, limitsPayload, readOverview } from "./limitsContract";
import type { Budget, Overview } from "./limitsContract";

const SETTINGS = "/admin/chat/api/panel/runtime-settings";
const OVERVIEW = "/api/v1/admin/limits/overview";

// Both languages are kept, so a language switch neither reloads the page's data nor drops unsaved drafts.
type Message = { error: boolean; en: string; de: string } | null;
type Setter<T> = Dispatch<SetStateAction<T>>;

async function saveLimits(
  drafts: Record<string, string>, stored: Record<string, string> | null, setStored: Setter<Record<string, string> | null>,
  setDrafts: Setter<Record<string, string>>, setMessage: Setter<Message>, setSaving: Setter<boolean>, locale: Locale,
) {
  if (!stored) return;
  const built = limitsPayload(drafts, stored, locale);
  if ("error" in built) {
    setMessage({ error: true, en: built.error, de: built.error });
    return;
  }
  setSaving(true);
  setMessage(null);
  try {
    const saved = draftsFromSettings(await readJson<Record<string, unknown>>(SETTINGS, {
      method: "PUT", body: JSON.stringify(built.payload),
    }));
    setStored(saved);
    setDrafts(saved);
    setMessage({ error: false, en: "Saved: limits only.", de: "Gespeichert: nur die Limits." });
  } catch (failure) {
    const cause = failure instanceof Error ? failure.message : null;
    setMessage({ error: true, en: `Not saved: ${cause ?? "the change was refused"}.`,
      de: `Nicht gespeichert: ${cause ?? "Die Änderung wurde abgelehnt"}.` });
  } finally {
    setSaving(false);
  }
}

export function useLimitsAndBudgets() {
  const locale = useLocale();
  const [stored, setStored] = useState<Record<string, string> | null>(null);
  const [drafts, setDrafts] = useState<Record<string, string>>({});
  const [overview, setOverview] = useState<Overview | null>(null);
  const [overviewFailed, setOverviewFailed] = useState(false);
  const [message, setMessage] = useState<Message>(null);
  const [saving, setSaving] = useState(false);
  const [openOverrides, setOpenOverrides] = useState("");
  const [budget, setBudget] = useState<Budget | "new" | null>(null);

  const reloadOverview = useCallback(() => {
    setOverviewFailed(false);
    readJson<unknown>(OVERVIEW).then((payload) => setOverview(readOverview(payload))).catch(() => {
      setOverview(null);
      setOverviewFailed(true);
    });
  }, []);
  useEffect(() => {
    readJson<Record<string, unknown>>(SETTINGS)
      .then((settings) => {
        const read = draftsFromSettings(settings);
        setStored(read);
        setDrafts(read);
      })
      .catch(() => setMessage({ error: true, en: "The limits could not be loaded (platform admin role required).",
        de: "Die Limits konnten nicht geladen werden (Rolle Plattform-Admin erforderlich)." }));
    reloadOverview();
  }, [reloadOverview]);

  const save = () => saveLimits(drafts, stored, setStored, setDrafts, setMessage, setSaving, locale);
  return {
    stored, drafts, setDrafts, overview, overviewFailed, message, saving, openOverrides, setOpenOverrides, budget, setBudget,
    reloadOverview, save,
  };
}

export type LimitsPage = ReturnType<typeof useLimitsAndBudgets>;
