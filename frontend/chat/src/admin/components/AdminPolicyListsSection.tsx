import { useCallback, useEffect, useState } from "react";
import { text, useLocale } from "../../i18n/index";
import { readJson } from "../../features/format/adminPanelHelpers";
import {
  POLICY_LISTS_PATH,
  type PolicyListState,
  asNames,
  labelledToText,
  parsePolicyLists,
  refusalText,
  settingsToText,
  textToLabelled,
  textToNames,
  textToSettings,
  writePolicyList,
} from "./policyLists";
import { policyListDescription, policyListSeedText, policyListTitle } from "./policyListsText";
import "./policyLists.css";

type Codec = {
  hint: string;
  hintDe: string;
  toText: (values: unknown[], list: PolicyListState) => string;
  fromText: (text: string) => unknown;
};

// How each list is edited as plain text, one entry per line.
const CODECS: Record<string, Codec> = {
  weak_coding_model_families: {
    hint: "One model family per line (matched as part of the model id).",
    hintDe: "Eine Modellfamilie pro Zeile (Abgleich mit einem Teil der Modell-ID).",
    toText: (values) => asNames(values).join("\n"),
    fromText: textToNames,
  },
  model_capabilities: {
    hint: "One capability per line: key: label.",
    hintDe: "Eine Fähigkeit pro Zeile: Schlüssel: Bezeichnung.",
    toText: (values) => labelledToText(values, "key"),
    fromText: (text) => textToLabelled(text, "key"),
  },
  // A settings record, edited as `field: value` lines.
  workflow_proposal_settings: {
    hint: "timeout_seconds: 1-60.",
    hintDe: "timeout_seconds: 1–60.",
    toText: (_values, list) => settingsToText(list.settings),
    fromText: textToSettings,
  },
};

type PolicyListHeaderProps = {
  list: PolicyListState;
  codec: Codec;
  draft: string | null;
  busy: boolean;
  setDraft: (draft: string | null) => void;
  write: (reset: boolean) => Promise<void>;
};

function PolicyListHeader({ list, codec, draft, busy, setDraft, write }: PolicyListHeaderProps) {
  const locale = useLocale();
  return (
    <div className="policy-list__head">
      <h2 className="policy-list__title">{policyListTitle(list, locale)}</h2>
      {draft === null && (
        <div className="policy-list__actions">
          <button
            type="button"
            className="admin-panel__action-btn"
            onClick={() => setDraft(codec.toText(list.values, list))}
          >
            {text(locale, "Edit", "Bearbeiten")}
          </button>
          {!list.matchesSeed && (
            <button
              type="button"
              className="admin-panel__action-btn"
              disabled={busy}
              onClick={() => void write(true)}
            >
              {text(locale, "Reset to seed", "Auf Vorgabe zurücksetzen")}
            </button>
          )}
        </div>
      )}
    </div>
  );
}

type PolicyListEditorProps = {
  list: PolicyListState;
  codec: Codec;
  draft: string;
  busy: boolean;
  setDraft: (draft: string | null) => void;
  setError: (error: string) => void;
  write: (reset: boolean) => Promise<void>;
};

function PolicyListEditor({ list, codec, draft, busy, setDraft, setError, write }: PolicyListEditorProps) {
  const locale = useLocale();
  return (
    <div>
      <p className="admin-panel__hint">{text(locale, codec.hint, codec.hintDe)}</p>
      <textarea
        className="connector-field__input"
        aria-label={policyListTitle(list, locale)}
        rows={Math.min(16, list.values.length + 3)}
        style={{
          width: "100%",
          fontFamily: "monospace",
          fontSize: "var(--ds-text-xs)",
        }}
        value={draft}
        onChange={(event) => setDraft(event.target.value)}
      />
      <div className="admin-panel__form-actions">
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          disabled={busy}
          onClick={() => void write(false)}
        >
          {text(locale, "Save as next version", "Als nächste Version speichern")}
        </button>
        <button
          type="button"
          className="admin-panel__action-btn"
          onClick={() => {
            setDraft(null);
            setError("");
          }}
        >
          {text(locale, "Cancel", "Abbrechen")}
        </button>
      </div>
    </div>
  );
}

function PolicyListFacts({ list }: { list: PolicyListState }) {
  const locale = useLocale();
  return (
    <>
      {list.pinned.length > 0 && (
        <p className="policy-list__pinned">
          {text(locale, "Pinned by code (cannot be removed):", "Im Code festgelegt (nicht entfernbar):")}{" "}
          <code>{list.pinned.join(", ")}</code>
        </p>
      )}
      {/* For support and audits: the stored key and its seed, below what the list is for. */}
      <p className="policy-list__meta" data-testid="policy-list-meta">
        {text(locale, "Technical key:", "Technischer Schlüssel:")} <code>{list.key}</code> · {policyListSeedText(list, locale)}
      </p>
    </>
  );
}

function PolicyListCard({
  list,
  onChanged,
}: {
  list: PolicyListState;
  onChanged: () => void;
}) {
  const locale = useLocale();
  const codec = CODECS[list.listId];
  const [draft, setDraft] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  if (!codec) return null;

  const write = async (reset: boolean) => {
    setBusy(true);
    setError("");
    const path = `${POLICY_LISTS_PATH}/${encodeURIComponent(list.listId)}`;
    const result = reset
      ? await writePolicyList(`${path}/reset`, "POST")
      : await writePolicyList(path, "PUT", {
          values: codec.fromText(draft ?? ""),
          expected_version: list.version,
        });
    setBusy(false);
    if (!result.ok) {
      setError(result.refusal ? refusalText(result.refusal)
        : text(locale, `Request failed (${result.status}).`, `Anfrage fehlgeschlagen (${result.status}).`));
      return;
    }
    setDraft(null);
    onChanged();
  };

  return (
    <div className="admin-card policy-list">
      <PolicyListHeader list={list} codec={codec} draft={draft} busy={busy} setDraft={setDraft} write={write} />
      <div className="connector-tool__desc">{policyListDescription(list, locale)}</div>
      {draft === null ? (
        <pre className="policy-list__values">{codec.toText(list.values, list)}</pre>
      ) : (
        <PolicyListEditor list={list} codec={codec} draft={draft} busy={busy} setDraft={setDraft} setError={setError} write={write} />
      )}
      <PolicyListFacts list={list} />
      {error && (
        <div className="admin-panel__error" role="alert">
          {error}
        </div>
      )}
    </div>
  );
}

/** "Policy lists (governed)": admin-editable product policy with a code seed. */
export function AdminPolicyListsSection() {
  const locale = useLocale();
  const [lists, setLists] = useState<PolicyListState[] | null>(null);
  const [failed, setFailed] = useState(false);

  const load = useCallback(() => {
    readJson<unknown>(POLICY_LISTS_PATH)
      .then((payload) => {
        setLists(parsePolicyLists(payload));
        setFailed(false);
      })
      .catch(() => setFailed(true));
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="admin-panel__subsection" style={{ marginTop: "1rem" }}>
      <div
        className="admin-panel__section-header"
        style={{ marginBottom: "0.5rem" }}
      >
        <span>{text(locale, "Policy lists (governed)", "Richtlinienlisten (verwaltet)")}</span>
      </div>
      <p className="admin-panel__hint">
        {text(
          locale,
          "Product policy with a code seed: weak coding model families, the model capability catalog for runtime tags and workflow requirements, the diagram types the diagram decision offers, and the workflow proposal settings (timeout). Each edit is validated, stored as the next version and audited.",
          "Produktrichtlinien mit einer Vorgabe im Code: Modellfamilien mit schwacher Programmierleistung, der Katalog der Modellfähigkeiten für Laufzeitkennzeichnungen und Workflow-Anforderungen, die angebotenen Diagrammtypen und die Einstellungen für Workflow-Vorschläge (Zeitlimit). Jede Änderung wird geprüft, als nächste Version gespeichert und protokolliert.",
        )}
      </p>
      {failed && (
        <div className="admin-panel__empty-state">
          {text(locale, "The policy lists could not be loaded.", "Die Richtlinienlisten konnten nicht geladen werden.")}
        </div>
      )}
      {lists?.map((list) => (
        <PolicyListCard key={list.listId} list={list} onChanged={load} />
      ))}
    </div>
  );
}
