import { useState } from "react";

import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import { text, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { PanelFooterSlotContext } from "../../../layout/PanelFooterSlot";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { CatalogSwitch } from "../modelCatalog/CatalogSwitch";
import { ActionMenu, type ActionMenuItem } from "../../../features/workflowSurfaces/ActionMenu";
import "../modelCatalog/modelCatalog.css";
import { ProviderLiteLlmGatewaySection } from "./ProviderLiteLlmGatewaySection";
import { SwitchOffProvider } from "./SwitchOffProvider";
import { connectionView } from "./providerConnection";
import { attentionFirst, matchesState, useNewProviders, useRequestedProvider, type ProviderState } from "./providerListState";
import { LITELLM_GATEWAY_DRIVER } from "./litellmGatewayTypes";
import type { ProviderTabCtx } from "./types";
import { useProviderToggle, type ToggleFailure } from "./useProviderToggle";

type ProvidersListProps = {
  ctx: ProviderTabCtx;
};

const STATE_OPTIONS: [ProviderState, string, string][] = [["", "Any state", "Jeder Zustand"], ["attention", "Needs attention", "Handlungsbedarf"],
  ["on", "Enabled", "Aktiviert"], ["off", "Disabled", "Deaktiviert"]];

// The table columns: name, connection, state and the Enabled switch.
function providerColumns(onToggle: (provider: any, next: boolean) => void, isNew: (id: string) => boolean, locale: Locale): DataTableColumn<any>[] {
  return [
    { key: "name", header: "Name", nowrap: true, render: (p) => (
      <span data-testid={`provider-card-${p.id}`}>
        {p.display_name}{isNew(p.id) ? <> <StatusLabel label={text(locale, "New", "Neu")} tone="info" testId={`provider-new-${p.id}`} /></> : null}
      </span>
    ) },
    { key: "details", header: text(locale, "Connection", "Verbindung"), grow: true, render: (p) => connectionView(p, locale).meta || "—" },
    { key: "state", header: text(locale, "State", "Zustand"), nowrap: true, render: (p) => {
      const view = connectionView(p, locale);
      return <StatusLabel label={view.status} tone={view.tone === "attention" ? "attention" : "neutral"} />;
    } },
    { key: "enabled", header: text(locale, "Enabled", "Aktiviert"), nowrap: true, align: "end", render: (p) => (
      <CatalogSwitch on={Boolean(p.is_active)} label={text(locale, `${p.display_name}: enabled`, `${p.display_name}: aktiviert`)}
        testId={`provider-enabled-${p.id}`} onChange={(next) => onToggle(p, next)} />
    ) },
  ];
}

// The ⋯ menu shared by a provider's row and its panel.
function providerMenuItems(provider: any, locale: Locale, onModels: () => void, onDelete: () => void): ActionMenuItem[] {
  return [
    { label: text(locale, "Models", "Modelle"), onSelect: onModels },
    { label: text(locale, "Delete provider…", "Anbieter löschen…"), danger: true, onSelect: onDelete, testId: `provider-delete-${provider.id}` },
  ];
}

// Models › Providers: one full-width table row per connection with its kind, health and an Enabled
// switch; the row opens the connection fields in a side panel. "Models" (opens the Model catalog) and "Delete
// provider…" sit in the row's and the panel's ⋯ menu. Model choices live in the Model catalog.
export function ProvidersList({ ctx }: ProvidersListProps) {
  const {
    expandedProvider,
    handleDeleteProvider,
    handleToggleProvider,
    providers,
  } = ctx;
  const locale = useLocale();
  const { openAdminTab } = useAdminNavigation();
  const toggle = useProviderToggle();
  const [state, setState] = useState<ProviderState>("");
  // The panel footer the gateway form puts its Reset / Save changes into.
  const [footerSlot, setFooterSlot] = useState<HTMLElement | null>(null);

  const ids: string[] = providers.map((raw: any) => raw.id);
  const isNew = useNewProviders(ids);
  const openProvider = (id: string) => { if (expandedProvider !== id) void handleToggleProvider(id); };
  useRequestedProvider(ids, openProvider);

  const rows = attentionFirst<any>(providers.map((raw: any) => ({ ...raw, is_active: toggle.active[raw.id] ?? raw.is_active })));
  const shown = rows.filter((p) => matchesState(p, state));
  const open = rows.find((p: any) => p.id === expandedProvider) ?? null;
  const menuItems = (p: any) => providerMenuItems(p, locale, () => openAdminTab("modelCatalog"),
    () => void handleDeleteProvider(p.id, p.display_name));
  const close = () => {
    if (open) void handleToggleProvider(open.id);
  };
  const { failure, confirming } = toggle;

  return (
    <>
      {rows.length > 1 ? <ProviderFilter rows={rows} state={state} setState={setState} shown={shown.length} /> : null}
      {failure && !confirming ? (
        <ProviderToggleError failure={failure} busy={toggle.busy} onRetry={() => void toggle.save(failure.provider, failure.next)} />
      ) : null}
      <DataTable<any>
        label={text(locale, "Providers", "Anbieter")}
        testId="providers-table"
        rows={shown}
        rowKey={(p) => p.id}
        selectedKey={expandedProvider ?? null}
        onOpen={(p) => openProvider(p.id)}
        empty={rows.length
          ? { text: text(locale, "No provider has this state.", "Kein Anbieter hat diesen Zustand."),
            action: { label: text(locale, "Show all", "Alle anzeigen"), onClick: () => setState("") } }
          : { text: text(locale, "No providers configured yet.", "Noch keine Anbieter eingerichtet.") }}
        rowMenu={(p) => <ActionMenu row={{ objectName: p.display_name || text(locale, "provider", "Anbieter") }} items={menuItems(p)} />}
        columns={providerColumns(toggle.request, isNew, locale)}
      />
      {confirming ? (
        <SwitchOffProvider provider={confirming} busy={toggle.busy} error={failure?.text ?? null}
          onConfirm={() => void toggle.save(confirming, false)} onCancel={toggle.cancel} />
      ) : null}
      {open ? (
        <ProviderPanel ctx={ctx} open={open} menuItems={menuItems(open)} footerSlot={footerSlot} onFooterSlot={setFooterSlot} onClose={close} />
      ) : null}
    </>
  );
}

// A refused Enabled change: its cause and a retry of the same change.
function ProviderToggleError({ failure, busy, onRetry }: { failure: ToggleFailure; busy: boolean; onRetry: () => void }) {
  const locale = useLocale();
  return (
    <p className="admin-panel__error" role="alert" data-testid="provider-toggle-error">
      {failure.text}{" "}
      <button type="button" className="ds-link-button" data-testid="provider-toggle-retry" disabled={busy}
        onClick={onRetry}>{text(locale, "Try again", "Erneut versuchen")}</button>
    </p>
  );
}

function ProviderFilter({ rows, state, setState, shown }: {
  rows: any[]; state: ProviderState; setState: (state: ProviderState) => void; shown: number;
}) {
  const locale = useLocale();
  return (
    <div className="model-catalog__row-group">
      <select className="admin-users__toolbar-select" aria-label={text(locale, "State", "Zustand")} value={state} data-testid="provider-filter-state"
        onChange={(event) => setState(event.target.value as ProviderState)}>
        {STATE_OPTIONS.map(([value, english, german]) => (
          <option key={value} value={value}>{text(locale, english, german)} ({rows.filter((row) => matchesState(row, value)).length})</option>
        ))}
      </select>
      <span className="model-catalog__sub" role="status" data-testid="provider-count">{shown}{text(locale, " of ", " von ")}{rows.length}{text(locale, " providers", " Anbietern")}</span>
    </div>
  );
}

function ProviderPanel({ ctx, open, menuItems, footerSlot, onFooterSlot, onClose }: {
  ctx: ProviderTabCtx;
  open: any;
  menuItems: ActionMenuItem[];
  footerSlot: HTMLElement | null;
  onFooterSlot: (slot: HTMLElement | null) => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const connection = connectionView(open, locale);
  return (
    <SidePanel
      title={open.display_name || text(locale, "Provider", "Anbieter")}
      subtitle={connection.meta || undefined}
      onClose={onClose}
      testId="provider-panel"
      headerActions={(
        <>
          <StatusLabel label={connection.status}
            tone={connection.tone === "attention" ? "attention" : "neutral"} />
          <ActionMenu row={{ objectName: open.display_name || text(locale, "provider", "Anbieter") }} items={menuItems} />
        </>
      )}
      footer={open.driver === LITELLM_GATEWAY_DRIVER
        ? <div ref={onFooterSlot} className="ds-panel__footer-slot" data-testid="provider-panel-footer" />
        : undefined}
    >
      <PanelFooterSlotContext.Provider value={footerSlot}>
      <div className="provider-connection__body">
        {open.driver === LITELLM_GATEWAY_DRIVER ? <ProviderLiteLlmGatewaySection ctx={ctx} provider={open} /> : null}
      </div>
      </PanelFooterSlotContext.Provider>
    </SidePanel>
  );
}
