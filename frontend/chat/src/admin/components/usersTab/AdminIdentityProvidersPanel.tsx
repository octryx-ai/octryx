import type { Dispatch, FormEvent, SetStateAction } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { DataTable, type DataTableColumn } from "../../../layout/DataTable";
import { FormSection } from "../../../layout/FormSection";
import { SidePanel } from "../../../layout/SidePanel";
import { StatusLabel } from "../../../layout/StatusLabel";
import { AdminHeaderActions } from "../../../features/navigation/AdminHeaderSlot";
import { OidcRedirectUri } from "./AdminSsoSetupGuide";
import { IdentityProviderPanel } from "./IdentityProviderPanel";
import { OidcProviderCreateFields } from "./OidcProviderCreateFields";
import type { NewOidcProvider } from "./oidcProviderDraft";
import { SignInPasswordCard } from "./SignInPasswordCard";
import "./identityPages.css";
import type {
  AdminIdentityGroupRow,
  AdminIdentityProviderRow,
  AdminRoleRow,
} from "./identityTypes";
import type { IdentityProviderMappingDraft } from "./useAdminIdentityProviders";
import {
  useProviderCreatePanel,
  useProviderErrorPlace,
  useProviderSettingsPanel,
  type CreateProvider,
  type SaveProvider,
  type UpdateProviderDraft,
} from "./useProviderPanels";
import { SectionNote } from "./userEditPanelParts";

type AdminIdentityProvidersPanelProps = {
  providers: AdminIdentityProviderRow[];
  drafts: Record<string, IdentityProviderMappingDraft>;
  roles: AdminRoleRow[];
  groups: AdminIdentityGroupRow[];
  loading: string | null;
  error: string | null;
  onRefresh: () => void;
  onCreateProvider: CreateProvider;
  onUpdateDraft: UpdateProviderDraft;
  onSave: SaveProvider;
};

const CREATE_FORM_ID = "oidc-provider-create-form";

const providerColumns = (locale: Locale): DataTableColumn<AdminIdentityProviderRow>[] => [
  { key: "name", header: t(locale, "Name", "Name"), grow: true, minWidth: "10rem", render: (provider) => provider.name },
  { key: "type", header: t(locale, "Type", "Typ"), nowrap: true, render: (provider) => (provider.providerType || "").toUpperCase() || "—" },
  { key: "issuer", header: t(locale, "Issuer", "Aussteller"), nowrap: true, clip: "20rem",
    render: (provider) => <span title={provider.issuerUrl || undefined}>{provider.issuerUrl || t(locale, "Not set", "Nicht festgelegt")}</span> },
  { key: "provisioning", header: t(locale, "New users", "Neue Benutzer"), nowrap: true,
    render: (provider) => (provider.autoProvisionUsers ? t(locale, "Created at first sign-in", "Bei erster Anmeldung erstellt")
      : t(locale, "Must exist first", "Müssen vorher bestehen")) },
  { key: "state", header: t(locale, "State", "Status"), nowrap: true,
    render: (provider) => <StatusLabel tone="neutral" label={provider.isActive ? t(locale, "Active", "Aktiv") : t(locale, "Off", "Aus")} /> },
];

function OidcProviderCreatePanel({ loading, error, newProvider, setNewProvider, onSubmit, onClose }: {
  loading: string | null;
  error: string | null;
  newProvider: NewOidcProvider;
  setNewProvider: Dispatch<SetStateAction<NewOidcProvider>>;
  onSubmit: (event: FormEvent) => void;
  onClose: () => void;
}) {
  const locale = useLocale();
  const title = t(locale, "Register OIDC provider", "OIDC-Anbieter registrieren");
  return (
    <SidePanel
      title={title}
      onClose={onClose}
      testId="oidc-provider-create-panel"
      footer={(
        <>
          <button type="button" className="admin-panel__action-btn" onClick={onClose}>{t(locale, "Cancel", "Abbrechen")}</button>
          <button
            type="submit"
            form={CREATE_FORM_ID}
            className="admin-panel__action-btn admin-panel__action-btn--primary"
            disabled={loading === "create"}
            data-testid="oidc-provider-create-submit"
          >
            {loading === "create" ? t(locale, "Registering...", "Wird registriert…") : t(locale, "Register provider", "Anbieter registrieren")}
          </button>
        </>
      )}
    >
      <form id={CREATE_FORM_ID} onSubmit={onSubmit} aria-label={title}>
        <FormSection title={t(locale, "At your identity provider", "Bei Ihrem Identitätsanbieter")}>
          <OidcRedirectUri />
        </FormSection>
        <FormSection title={t(locale, "Provider", "Anbieter")}>
          <OidcProviderCreateFields value={newProvider} onChange={setNewProvider} />
        </FormSection>
        <SectionNote note={error ? { tone: "error", text: error } : null} />
      </form>
    </SidePanel>
  );
}

function ProvidersHeaderActions({ onRefresh, onCreate }: { onRefresh: () => void; onCreate: () => void }) {
  const locale = useLocale();
  return (
    <AdminHeaderActions>
      <button type="button" className="admin-panel__action-btn" onClick={onRefresh} data-testid="oidc-providers-refresh">
        {t(locale, "Refresh", "Aktualisieren")}
      </button>
      <button
        type="button"
        className="admin-panel__action-btn admin-panel__action-btn--primary"
        onClick={onCreate}
        data-testid="oidc-provider-create-open"
      >
        {t(locale, "Register OIDC provider", "OIDC-Anbieter registrieren")}
      </button>
    </AdminHeaderActions>
  );
}

export function AdminIdentityProvidersPanel({
  providers, drafts, roles, groups, loading, error, onRefresh, onCreateProvider, onUpdateDraft, onSave,
}: AdminIdentityProvidersPanelProps) {
  const locale = useLocale();
  const { errorAt, setErrorAt, leavePanelError } = useProviderErrorPlace();
  const { openId, saveNote, openSettings, handleSave, updateDraft, closeSettings } =
    useProviderSettingsPanel({ drafts, onUpdateDraft, onSave, setErrorAt, leavePanelError });
  const { showCreate, newProvider, setNewProvider, openCreate, closeCreate, handleCreate } =
    useProviderCreatePanel({ onCreateProvider, openSettings, setErrorAt, leavePanelError });
  const openProvider = providers.find((provider) => provider.id === openId) ?? null;
  const refresh = () => {
    setErrorAt("page");
    onRefresh();
  };

  const pageError = errorAt === "page" ? error : null;
  const unread = Boolean(pageError) && providers.length === 0 && loading !== "load";
  const activeSsoProviders = unread || (loading === "load" && providers.length === 0) ? null
    : providers.filter((row) => (row.providerType || "").toLowerCase() === "oidc" && row.isActive).length;

  return (
    <>
    <ProvidersHeaderActions onRefresh={refresh} onCreate={openCreate} />
    <section className="admin-users__providers">
      {pageError && !unread ? <div className="admin-panel__error" role="alert">{pageError}</div> : null}
      {showCreate ? (
        <OidcProviderCreatePanel loading={loading} newProvider={newProvider} setNewProvider={setNewProvider}
          error={errorAt === "create" ? error : null} onSubmit={handleCreate} onClose={closeCreate} />
      ) : null}
      <DataTable<AdminIdentityProviderRow>
        label={t(locale, "Identity providers", "Identitätsanbieter")}
        testId="oidc-providers-table"
        loading={loading === "load" && providers.length === 0}
        rows={providers}
        rowKey={(provider) => provider.id}
        selectedKey={openId}
        onOpen={(provider) => openSettings(provider.id)}
        empty={unread
          ? { text: t(locale, `The identity providers could not be confirmed. ${pageError}`,
              `Die Identitätsanbieter konnten nicht bestätigt werden. ${pageError}`),
            action: { label: t(locale, "Try again", "Erneut versuchen"), onClick: refresh }, testId: "oidc-providers-unread" }
          : { text: t(locale, "No identity provider registered yet.", "Noch kein Identitätsanbieter registriert."),
            action: { label: t(locale, "Register OIDC provider", "OIDC-Anbieter registrieren"), onClick: openCreate },
            testId: "oidc-providers-empty" }}
        columns={providerColumns(locale)}
      />
      {openProvider && drafts[openProvider.id] ? (
        <IdentityProviderPanel provider={openProvider} draft={drafts[openProvider.id]} roles={roles} groups={groups}
          saving={loading === `save:${openProvider.id}`}
          note={saveNote ?? (errorAt === "save" && error ? { tone: "error", text: error } : null)}
          onUpdateDraft={updateDraft}
          onSave={handleSave} onClose={() => closeSettings(openProvider)} />
      ) : null}
    </section>
    <SignInPasswordCard activeSsoProviders={activeSsoProviders} />
    </>
  );
}
