import { useState } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { readJson } from "../../../features/format/adminPanelHelpers";

const PROVIDERS_PATH = "/admin/chat/api/panel/providers";

export type ToggleFailure = { provider: Record<string, any>; next: boolean; text: string };

function failureText(provider: Record<string, any>, next: boolean, error: unknown, locale: Locale): string {
  const cause = error instanceof Error || (error && typeof error === "object" && "message" in error) ? String((error as Error).message) : "";
  const reason = (cause || text(locale, "the request failed", "die Anfrage ist fehlgeschlagen")).replace(/\.$/, "");
  return text(locale, `${provider.display_name || "The provider"} could not be ${next ? "enabled" : "disabled"}: ${reason}.`,
    `${provider.display_name || "Der Anbieter"} konnte nicht ${next ? "aktiviert" : "deaktiviert"} werden: ${reason}.`);
}

// The Enabled switches: the stored state wins over a refused change, switching off a provider whose models are
// enabled is confirmed first, and a refusal keeps its cause with a retry.
export function useProviderToggle() {
  const locale = useLocale();
  const [active, setActive] = useState<Record<string, boolean>>({});
  const [failure, setFailure] = useState<ToggleFailure | null>(null);
  const [confirming, setConfirming] = useState<Record<string, any> | null>(null);
  const [busy, setBusy] = useState(false);

  const save = async (provider: Record<string, any>, next: boolean) => {
    setFailure(null);
    setBusy(true);
    try {
      const updated = await readJson<Record<string, any>>(`${PROVIDERS_PATH}/${encodeURIComponent(provider.id)}`, {
        method: "PUT",
        body: JSON.stringify({ is_active: next }),
      });
      setActive((current) => ({ ...current, [provider.id]: updated?.is_active !== false && next }));
      setConfirming(null);
    } catch (error) {
      setFailure({ provider, next, text: failureText(provider, next, error, locale) });
    } finally {
      setBusy(false);
    }
  };
  const request = (provider: Record<string, any>, next: boolean) => {
    setFailure(null);
    if (!next && Number(provider.active_model_count) > 0) setConfirming(provider);
    else void save(provider, next);
  };
  const cancel = () => { setConfirming(null); setFailure(null); };

  return { active, failure, confirming, busy, request, save, cancel };
}
