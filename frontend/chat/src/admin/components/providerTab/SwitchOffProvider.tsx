import { useEffect, useState } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import { loadCatalog } from "../modelCatalog/modelCatalogApi";
import { readCatalog, usedByText, type CatalogRow } from "../modelCatalog/modelCatalogContract";

const roleText = (row: CatalogRow, locale: Locale): string => [
  row.orderPosition === 1 ? text(locale, "platform default", "Plattformstandard")
    : row.orderPosition ? text(locale, `#${row.orderPosition} in the platform order`, `Nr. ${row.orderPosition} in der Plattformreihenfolge`) : "",
  row.usedBy ? text(locale, `used by ${usedByText(row)}`, `genutzt von ${usedByText(row, "de")}`) : "",
].filter(Boolean).join(", ");

// Asked before a provider with enabled models is switched off: which models, defaults and Workspaces it affects.
export function SwitchOffProvider({ provider, busy, error, onConfirm, onCancel }: {
  provider: Record<string, any>;
  busy: boolean;
  error: string | null;
  onConfirm: () => void;
  onCancel: () => void;
}) {
  const locale = useLocale();
  const [rows, setRows] = useState<CatalogRow[] | null>(null);
  const [unknown, setUnknown] = useState(false);

  useEffect(() => {
    let cancelled = false;
    loadCatalog()
      .then((payload) => { if (!cancelled) setRows(readCatalog(payload).models.filter((row) => row.provider.id === provider.id && row.enabled)); })
      .catch(() => { if (!cancelled) setUnknown(true); });
    return () => { cancelled = true; };
  }, [provider.id]);

  return (
    <ConfirmDialog title={text(locale, `Switch off ${provider.display_name || "this provider"}?`, `${provider.display_name || "Diesen Anbieter"} ausschalten?`)}
      confirmLabel={text(locale, "Switch off", "Ausschalten")} busy={busy} error={error}
      confirmDisabled={!rows && !unknown} onConfirm={onConfirm} onCancel={onCancel}>
      <div data-testid="provider-switch-off-impact">
        <p>{text(locale, "Its models are then not offered in any Workspace and not used as fallback.",
          "Die Modelle dieses Anbieters werden dann in keinem Workspace angeboten und nicht als Ausweichmodell genutzt.")}</p>
        {!rows && !unknown ? <p role="status">{text(locale, "Checking which models are affected…", "Es wird geprüft, welche Modelle betroffen sind…")}</p> : null}
        {unknown ? <p role="status">{text(locale, "Enabled models affected: ", "Betroffene aktivierte Modelle: ")}{Number(provider.active_model_count)}{text(locale,
          ". Their names, defaults and Workspaces could not be loaded.", ". Ihre Namen, Standards und Workspaces konnten nicht geladen werden.")}</p> : null}
        {rows?.length ? (
          <ul className="provider-impact__list">
            {rows.map((row) => <li key={row.id}><b>{row.displayName}</b>{roleText(row, locale) ? ` · ${roleText(row, locale)}` : ""}</li>)}
          </ul>
        ) : null}
      </div>
    </ConfirmDialog>
  );
}
