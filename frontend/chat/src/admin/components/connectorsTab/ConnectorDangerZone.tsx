import { text, useLocale } from "../../../i18n/index";
import { useState, type ReactNode } from "react";

import { ConfirmDialog } from "../../../features/confirm/ConfirmDialog";
import type { ActionMenuItem } from "../../../features/workflowSurfaces/ActionMenu";
import { ConnectorRemovalImpact, type ConnectorUsage } from "./ConnectorRemovalImpact";

type ConnectorRef = { tool_name: string; label: string; is_active: boolean; configured: boolean };

type LifecycleContext = {
  handleDeleteConnector: (toolName: string, confirmName: string) => Promise<unknown>;
  handleSetConnectorActive: (toolName: string, isActive: boolean) => Promise<unknown>;
  readJson: <T>(url: string) => Promise<T>;
};

type LifecycleSetters = {
  setBusy: (busy: boolean) => void;
  setError: (error: string | null) => void;
  setUsage: (usage: ConnectorUsage | null) => void;
  setRemoving: (removing: boolean) => void;
};

function connectorLifecycleActions(
  connector: ConnectorRef,
  { handleDeleteConnector, handleSetConnectorActive, readJson }: LifecycleContext,
  { setBusy, setError, setUsage, setRemoving }: LifecycleSetters,
) {
  const togglePause = async () => {
    setBusy(true);
    setError(null);
    try {
      await handleSetConnectorActive(connector.tool_name, !connector.is_active);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not change the connector.");
    } finally {
      setBusy(false);
    }
  };

  const openRemove = async () => {
    setError(null);
    setUsage(null);
    setRemoving(true);
    try {
      setUsage(await readJson<ConnectorUsage>(`/admin/chat/api/panel/connectors/${connector.tool_name}/usage`));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not check where the connector is used.");
    }
  };

  const remove = async (typed: string) => {
    setBusy(true);
    setError(null);
    try {
      await handleDeleteConnector(connector.tool_name, typed);
      setRemoving(false);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Not removed.");
    } finally {
      setBusy(false);
    }
  };

  return { togglePause, openRemove, remove };
}

// Pause/Resume and a guarded Remove of a configured connector. Remove lists what
// uses the connector and stays disabled until nothing does; the name must be typed to confirm.
// The connector's side panel shows Pause/Resume as its footer action and Remove… in its ⋯ menu.
export function useConnectorLifecycle(connector: ConnectorRef, ctx: Record<string, unknown>): {
  toggle: ReactNode;
  menuItems: ActionMenuItem[];
  dialog: ReactNode;
} {
  const locale = useLocale();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [usage, setUsage] = useState<ConnectorUsage | null>(null);
  const [removing, setRemoving] = useState(false);

  if (!connector.configured) return { toggle: null, menuItems: [], dialog: null };

  const { togglePause, openRemove, remove } = connectorLifecycleActions(
    connector,
    ctx as LifecycleContext,
    { setBusy, setError, setUsage, setRemoving },
  );
  const inUse = Boolean(usage && usage.references > 0);

  const toggle = (
    <>
      {error && !removing ? <span className="automation-tone--error" role="alert">{error}</span> : null}
      <button type="button" className="admin-panel__action-btn" disabled={busy} onClick={() => void togglePause()}
        data-testid="connector-toggle">
        {connector.is_active ? text(locale, "Pause", "Pausieren") : text(locale, "Resume", "Fortsetzen")}
      </button>
    </>
  );
  const dialog = removing ? (
    <ConfirmDialog
      title={text(locale, `Remove ${connector.label}?`, `${connector.label} entfernen?`)}
      confirmLabel={text(locale, "Remove connector", "Verbindung entfernen")}
      typeToConfirm={inUse || !usage ? undefined : connector.label}
      confirmDisabled={!usage || inUse}
      busy={busy}
      error={error}
      onCancel={() => setRemoving(false)}
      onConfirm={(typed) => void remove(typed)}
    >
      <ConnectorRemovalImpact usage={usage} />
    </ConfirmDialog>
  ) : null;
  return {
    toggle,
    menuItems: [{ label: text(locale, "Remove…", "Entfernen…"), danger: true, disabled: busy, onSelect: () => void openRemove(), testId: "connector-remove" }],
    dialog,
  };
}
