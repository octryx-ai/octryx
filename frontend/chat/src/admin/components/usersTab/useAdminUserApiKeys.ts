import { useCallback, useRef, useState, type FormEvent } from "react";

import { getLocale, text } from "../../../i18n/index";
import { createUserApiKey, listUserApiKeys, revokeUserApiKey } from "./adminUserApiKeyRequests";
import type { AdminReadJsonFn, AdminUserApiKeyRow, AdminUserRow } from "./identityTypes";

const DEFAULT_API_KEY_SCOPES = "read";

// The API key dialog's state. A request writes through currentState(): its setters do nothing once the dialog was
// closed or opened for another user.
function useApiKeyDialogState() {
  const [apiKeyUser, setApiKeyUser] = useState<AdminUserRow | null>(null);
  const [apiKeys, setApiKeys] = useState<AdminUserApiKeyRow[]>([]);
  const [apiKeyName, setApiKeyName] = useState("");
  // A key needs a scope; "read" (every read route) is the default the form starts from.
  const [apiKeyScopes, setApiKeyScopes] = useState(DEFAULT_API_KEY_SCOPES);
  const [apiKeyExpiresAt, setApiKeyExpiresAt] = useState("");
  const [apiKeyCreatedSecret, setApiKeyCreatedSecret] = useState<string | null>(
    null,
  );
  const [apiKeyLoading, setApiKeyLoading] = useState<string | null>(null);
  const [apiKeyError, setApiKeyError] = useState<string | null>(null);

  const generation = useRef(0);
  const currentState = useCallback(() => {
    const id = generation.current;
    return {
      setApiKeys: (value: Parameters<typeof setApiKeys>[0]) => { if (generation.current === id) setApiKeys(value); },
      setApiKeyCreatedSecret: (value: Parameters<typeof setApiKeyCreatedSecret>[0]) => { if (generation.current === id) setApiKeyCreatedSecret(value); },
      setApiKeyLoading: (value: Parameters<typeof setApiKeyLoading>[0]) => { if (generation.current === id) setApiKeyLoading(value); },
      setApiKeyError: (value: Parameters<typeof setApiKeyError>[0]) => { if (generation.current === id) setApiKeyError(value); },
      clearDraft: () => {
        if (generation.current !== id) return;
        setApiKeyName("");
        setApiKeyScopes(DEFAULT_API_KEY_SCOPES);
        setApiKeyExpiresAt("");
      },
    };
  }, []);

  const closeApiKeyDialog = useCallback(() => {
    generation.current += 1;
    setApiKeyLoading(null);
    setApiKeyUser(null);
    setApiKeys([]);
    setApiKeyName("");
    setApiKeyScopes(DEFAULT_API_KEY_SCOPES);
    setApiKeyExpiresAt("");
    setApiKeyCreatedSecret(null);
    setApiKeyError(null);
  }, []);

  return {
    apiKeyCreatedSecret, apiKeyError, apiKeyExpiresAt, apiKeyLoading, apiKeyName, apiKeyScopes, apiKeys, apiKeyUser,
    closeApiKeyDialog, currentState, setApiKeyExpiresAt, setApiKeyName, setApiKeyScopes, setApiKeyUser,
  };
}

export function useAdminUserApiKeys(readJson: AdminReadJsonFn) {
  const { currentState, setApiKeyUser, ...dialog } = useApiKeyDialogState();
  const { apiKeyExpiresAt, apiKeyName, apiKeyScopes, apiKeyUser, closeApiKeyDialog } = dialog;

  const loadUserApiKeys = useCallback(
    async (user: AdminUserRow) => {
      closeApiKeyDialog();
      setApiKeyUser(user);
      await listUserApiKeys(readJson, user, currentState());
    },
    [readJson, currentState, closeApiKeyDialog, setApiKeyUser],
  );

  const createApiKey = useCallback(
    async (event: FormEvent) => {
      event.preventDefault();
      if (!apiKeyUser) return;
      const state = currentState();
      const draft = { name: apiKeyName, scopes: apiKeyScopes, expiresAt: apiKeyExpiresAt, clear: state.clearDraft };
      await createUserApiKey(readJson, apiKeyUser, draft, state);
    },
    [apiKeyExpiresAt, apiKeyName, apiKeyScopes, apiKeyUser, readJson, currentState],
  );

  const revokeApiKey = useCallback(
    async (key: AdminUserApiKeyRow) => {
      if (!apiKeyUser) return;
      if (!confirm(text(getLocale(), `Revoke API key "${key.name}"?`, `API-Schlüssel „${key.name}“ widerrufen?`))) return;
      await revokeUserApiKey(readJson, apiKeyUser, key, currentState());
    },
    [apiKeyUser, readJson, currentState],
  );

  return { ...dialog, createApiKey, loadUserApiKeys, revokeApiKey };
}
