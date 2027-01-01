import { useCallback, useEffect, useState, type Dispatch, type SetStateAction } from "react";
import {
  loadPrivateHostAllowlist,
  savePrivateHostEntries,
} from "../components/connectorsTab/privateHostAllowlistApi";
import {
  addEntry,
  applyRefusal,
  draftFromEntries,
  entriesOf,
  removeEntry,
  type PrivateHostDraft,
} from "../components/connectorsTab/privateHostAllowlistModel";

export type PrivateHostAllowlistState = {
  drafts: PrivateHostDraft[];
  loading: boolean;
  loadError: string | null;
  inputs: Record<string, string>;
  inputRefusals: Record<string, string | null>;
  savingConnection: string | null;
  reload: () => Promise<void>;
  setInput: (connection: string, value: string) => void;
  add: (connection: string) => void;
  remove: (connection: string, rowKey: string) => void;
  discard: (connection: string) => void;
  save: (connection: string) => Promise<void>;
};

type SetDrafts = Dispatch<SetStateAction<PrivateHostDraft[]>>;

type DraftEditingArgs = {
  drafts: PrivateHostDraft[];
  inputs: Record<string, string>;
  setDrafts: SetDrafts;
  setInputs: Dispatch<SetStateAction<Record<string, string>>>;
  setInputRefusals: Dispatch<SetStateAction<Record<string, string | null>>>;
};

function updateDraft(
  setDrafts: SetDrafts,
  connection: string,
  change: (draft: PrivateHostDraft) => PrivateHostDraft,
) {
  setDrafts((current) =>
    current.map((draft) =>
      draft.connection === connection ? change(draft) : draft,
    ),
  );
}

// The local edits of a connection's list; nothing here reaches the server.
function createDraftEditing({
  drafts,
  inputs,
  setDrafts,
  setInputs,
  setInputRefusals,
}: DraftEditingArgs) {
  const setRefusal = (connection: string, reason: string | null) => {
    setInputRefusals((current) => ({ ...current, [connection]: reason }));
  };

  const setInput = (connection: string, value: string) => {
    setInputs((current) => ({ ...current, [connection]: value }));
    setRefusal(connection, null);
  };

  const add = (connection: string) => {
    const draft = drafts.find((item) => item.connection === connection);
    if (!draft) return;
    const result = addEntry(draft, inputs[connection] ?? "");
    if (!result.ok) {
      setRefusal(connection, result.reason);
      return;
    }
    updateDraft(setDrafts, connection, () => result.draft);
    setInputs((current) => ({ ...current, [connection]: "" }));
  };

  const remove = (connection: string, rowKey: string) => {
    updateDraft(setDrafts, connection, (draft) => removeEntry(draft, rowKey));
  };

  const discard = (connection: string) => {
    updateDraft(setDrafts, connection, (draft) =>
      draftFromEntries(connection, draft.saved),
    );
    setRefusal(connection, null);
  };

  return { setInput, add, remove, discard };
}

// Saves one list: the stored entries replace the draft, a refusal is marked on it.
async function saveDraft(draft: PrivateHostDraft, setDrafts: SetDrafts) {
  const { connection } = draft;
  const outcome = await savePrivateHostEntries(connection, entriesOf(draft));
  if (outcome.ok) {
    updateDraft(setDrafts, connection, () =>
      draftFromEntries(connection, outcome.entries),
    );
  } else {
    updateDraft(setDrafts, connection, (current) =>
      applyRefusal(current, outcome.refusal),
    );
  }
}

export function useAdminPrivateHostAllowlist(): PrivateHostAllowlistState {
  const [drafts, setDrafts] = useState<PrivateHostDraft[]>([]);
  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [inputs, setInputs] = useState<Record<string, string>>({});
  const [inputRefusals, setInputRefusals] = useState<
    Record<string, string | null>
  >({});
  const [savingConnection, setSavingConnection] = useState<string | null>(null);

  const reload = useCallback(async () => {
    setLoading(true);
    const outcome = await loadPrivateHostAllowlist();
    if (outcome.ok) {
      setDrafts(outcome.drafts);
      setLoadError(null);
    } else {
      setLoadError(outcome.code);
    }
    setLoading(false);
  }, []);

  useEffect(() => {
    void reload();
  }, [reload]);

  const save = async (connection: string) => {
    const draft = drafts.find((item) => item.connection === connection);
    if (!draft || savingConnection) return;
    setSavingConnection(connection);
    try {
      await saveDraft(draft, setDrafts);
    } finally {
      setSavingConnection(null);
    }
  };

  return {
    drafts,
    loading,
    loadError,
    inputs,
    inputRefusals,
    savingConnection,
    reload,
    ...createDraftEditing({ drafts, inputs, setDrafts, setInputs, setInputRefusals }),
    save,
  };
}
