// The "Register feed" form of the engineering knowledge federation panel.
import type { Dispatch, ReactNode, SetStateAction } from "react";
import { text as t, useLocale } from "../../i18n/index";
import type { FeedDraft } from "./engineeringKnowledgeFederationModel";

type FeedDraftState = {
  draft: FeedDraft;
  setDraft: Dispatch<SetStateAction<FeedDraft>>;
};

type Props = FeedDraftState & {
  canCreateFeed: boolean;
  saving: boolean;
  onCreate: () => void;
};

type FeedFieldProps = FeedDraftState & {
  label: string;
  field: keyof FeedDraft;
};

function FeedTextField({ label, field, draft, setDraft, placeholder }: FeedFieldProps & { placeholder: string }) {
  return (
    <label>
      <span className="admin-panel__form-label">{label}</span>
      <input
        className="admin-panel__form-input"
        value={draft[field]}
        onChange={(event) => setDraft((current) => ({ ...current, [field]: event.target.value }))}
        placeholder={placeholder}
      />
    </label>
  );
}

function FeedSelectField({ label, field, draft, setDraft, children }: FeedFieldProps & { children: ReactNode }) {
  return (
    <label>
      <span className="admin-panel__form-label">{label}</span>
      <select
        className="admin-panel__form-input"
        value={draft[field]}
        onChange={(event) => setDraft((current) => ({ ...current, [field]: event.target.value }))}
      >
        {children}
      </select>
    </label>
  );
}

export function AdminEngineeringKnowledgeFederationFeedForm({ draft, setDraft, canCreateFeed, saving, onCreate }: Props) {
  const locale = useLocale();
  const state = { draft, setDraft };
  return (
    <section className="admin-panel__form" style={{ marginTop: "0.9rem" }}>
      <div className="admin-panel__section-header">
        <span className="admin-panel__section-title">{t(locale, "Register feed", "Feed registrieren")}</span>
        <button
          type="button"
          className="admin-panel__action-btn admin-panel__action-btn--primary"
          onClick={onCreate}
          disabled={!canCreateFeed || saving}
        >
          {saving ? t(locale, "Creating...", "Wird erstellt…") : t(locale, "Create feed", "Feed erstellen")}
        </button>
      </div>
      <div className="admin-panel__form-grid">
        <FeedTextField {...state} label="Name" field="name" placeholder="Publisher Alpha" />
        <FeedSelectField {...state} label={t(locale, "Type", "Typ")} field="feed_type">
          <option value="subscriber">{t(locale, "Subscriber", "Abonnent")}</option>
          <option value="publisher">{t(locale, "Publisher", "Herausgeber")}</option>
        </FeedSelectField>
        <FeedTextField {...state} label={t(locale, "Publisher instance", "Instanz des Herausgebers")} field="publisher_instance_id"
          placeholder="publisher-alpha" />
        <FeedSelectField {...state} label={t(locale, "Sync mode", "Abgleichmodus")} field="sync_mode">
          <option value="manual">{t(locale, "Manual", "Manuell")}</option>
          <option value="polling">{t(locale, "Polling", "Regelmässige Abfrage")}</option>
          <option value="webhook">Webhook</option>
        </FeedSelectField>
        <FeedTextField {...state} label={t(locale, "Endpoint URL", "Endpunkt-URL")} field="endpoint_url"
          placeholder="https://publisher.example.invalid/knowledge/feed" />
        <FeedTextField {...state} label={t(locale, "Signing key ref", "Verweis auf Signaturschlüssel")} field="signing_key_ref"
          placeholder="secret://engineering-knowledge/local-signing" />
        <FeedTextField {...state} label={t(locale, "Verification key ref", "Verweis auf Prüfschlüssel")} field="verification_key_ref"
          placeholder="secret://engineering-knowledge/publisher-alpha" />
      </div>
    </section>
  );
}
