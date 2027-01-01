// The two side panels of the identity providers page: registering a provider, and one provider's sign-in settings.
import { useState, type FormEvent } from "react";

import { mappingProblems } from "./identityMappingRows";
import { createDraft } from "./identityProviderRequests";
import type { AdminIdentityProviderRow } from "./identityTypes";
import { EMPTY_OIDC_PROVIDER, type NewOidcProvider } from "./oidcProviderDraft";
import type { IdentityProviderMappingDraft } from "./useAdminIdentityProviders";
import type { SectionNoteValue } from "./userEditPanelParts";

export type CreateProvider = (payload: {
  name: string;
  issuerUrl: string;
  discoveryUrl: string;
  clientId: string;
  clientSecret: string;
  scopes: string;
}) => void | Promise<string | null>;

export type UpdateProviderDraft = (
  providerId: string,
  updater: (draft: IdentityProviderMappingDraft) => IdentityProviderMappingDraft,
) => void;

export type SaveProvider = (provider: AdminIdentityProviderRow) => void | Promise<boolean>;

type ErrorPlace = "page" | "create" | "save" | "none";

function isPending<T>(value: void | Promise<T>): value is Promise<T> {
  return typeof (value as { then?: unknown } | undefined)?.then === "function";
}

// The hook keeps one error; it is shown where its request was made, and not again once that panel closed.
export function useProviderErrorPlace() {
  const [errorAt, setErrorAt] = useState<ErrorPlace>("page");
  const leavePanelError = () => setErrorAt((current) => (current === "page" ? current : "none"));
  return { errorAt, setErrorAt, leavePanelError };
}

type PanelErrorControls = Pick<ReturnType<typeof useProviderErrorPlace>, "setErrorAt" | "leavePanelError">;

export function useProviderSettingsPanel({ drafts, onUpdateDraft, onSave, setErrorAt, leavePanelError }: PanelErrorControls & {
  drafts: Record<string, IdentityProviderMappingDraft>;
  onUpdateDraft: UpdateProviderDraft;
  onSave: SaveProvider;
}) {
  // Providers are table rows; a row opens its settings in the side panel (like users, roles, groups).
  const [openId, setOpenId] = useState<string | null>(null);
  const [saveNote, setSaveNote] = useState<SectionNoteValue>(null);

  const openSettings = (id: string) => {
    leavePanelError();
    setSaveNote(null);
    setOpenId(id);
  };

  const handleSave = (provider: AdminIdentityProviderRow) => {
    const draft = drafts[provider.id];
    if (draft && mappingProblems([...draft.groupRoleMappings, ...draft.groupGroupMappings]).length) {
      setSaveNote({ tone: "error", text: "Nothing was saved. Complete the marked mapping rows first." });
      return;
    }
    setSaveNote(null);
    setErrorAt("save");
    const request = onSave(provider);
    if (isPending(request)) void request.then((saved) => { if (saved) setSaveNote({ tone: "ok", text: "Sign-in settings saved." }); });
  };

  const updateDraft: UpdateProviderDraft = (id, updater) => {
    setSaveNote(null);
    onUpdateDraft(id, updater);
  };

  // Closing drops what was not saved: the next opening shows the stored settings.
  const closeSettings = (provider: AdminIdentityProviderRow) => {
    onUpdateDraft(provider.id, () => createDraft(provider));
    setOpenId(null);
  };

  return { openId, saveNote, openSettings, handleSave, updateDraft, closeSettings };
}

export function useProviderCreatePanel({ onCreateProvider, openSettings, setErrorAt, leavePanelError }: PanelErrorControls & {
  onCreateProvider: CreateProvider;
  openSettings: (id: string) => void;
}) {
  const [showCreate, setShowCreate] = useState(false);
  const [newProvider, setNewProvider] = useState<NewOidcProvider>(EMPTY_OIDC_PROVIDER);

  const openCreate = () => {
    leavePanelError();
    setShowCreate(true);
  };
  const closeCreate = () => setShowCreate(false);

  const handleCreate = (event: FormEvent) => {
    event.preventDefault();
    const finish = (id?: string) => {
      setNewProvider(EMPTY_OIDC_PROVIDER);
      setShowCreate(false);
      if (id) openSettings(id);
    };
    setErrorAt("create");
    const request = onCreateProvider(newProvider);
    if (isPending(request)) void request.then((id) => { if (id) finish(id); });
    else finish();
  };

  return { showCreate, newProvider, setNewProvider, openCreate, closeCreate, handleCreate };
}
