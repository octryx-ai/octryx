import { useState } from "react";
import { text as t, useLocale } from "../../../i18n/index";
import type { ReadJsonFn } from "../../hooks/useAdminRuntimeManagement.types";
import { RuntimeField, RuntimeSettingsGroup } from "./RuntimeSettingsGroup";
import type { RuntimeTabCtx } from "./types";

const ARTIFACT_STORE_FIELDS = [
  "artifact_store_backend",
  "artifact_store_bucket",
  "artifact_store_prefix",
  "artifact_store_s3_region",
  "artifact_store_s3_endpoint_url",
] as const;

type ArtifactStoreField = (typeof ARTIFACT_STORE_FIELDS)[number];
type ArtifactStoreDraft = Record<ArtifactStoreField, string>;

function draftFrom(source: Record<string, unknown> | null | undefined): ArtifactStoreDraft {
  const draft = {} as ArtifactStoreDraft;
  for (const field of ARTIFACT_STORE_FIELDS) {
    draft[field] = String(source?.[field] ?? "") || (field === "artifact_store_backend" ? "filesystem" : "");
  }
  return draft;
}

// The draft of the artifact-store fields, changed one field at a time and saved with its own narrow PUT.
function useArtifactStoreDraft(ctx: RuntimeTabCtx) {
  const locale = useLocale();
  const readJson = ctx.readJson as ReadJsonFn;
  const [draft, setDraft] = useState<ArtifactStoreDraft>(() => draftFrom(ctx.runtimeSettings));
  const [saving, setSaving] = useState(false);
  const [message, setMessage] = useState<{ tone: "ok" | "error"; text: string } | null>(null);
  const change = (field: ArtifactStoreField, value: string) =>
    setDraft((prev) => ({ ...prev, [field]: value }));

  const save = async () => {
    setSaving(true);
    setMessage(null);
    try {
      const updated = await readJson<Record<string, unknown>>("/admin/chat/api/panel/runtime-settings", {
        method: "PUT",
        body: JSON.stringify(draft),
      });
      setDraft(draftFrom(updated));
      setMessage({ tone: "ok", text: t(locale, "Artifact store settings saved.", "Einstellungen des Artefaktspeichers gespeichert.") });
    } catch (err) {
      setMessage({
        tone: "error",
        text: err instanceof Error ? err.message
          : t(locale, "Failed to save artifact store settings", "Die Einstellungen des Artefaktspeichers konnten nicht gespeichert werden"),
      });
    } finally {
      setSaving(false);
    }
  };

  return { draft, saving, message, change, save };
}

// Large tool artifacts and outputs. Saved on its own with a narrow PUT carrying
// only the artifact-store fields.
export function RuntimeArtifactStoreFields({ ctx }: { ctx: RuntimeTabCtx }) {
  const locale = useLocale();
  const { draft, saving, message, change, save } = useArtifactStoreDraft(ctx);

  const textField = (field: ArtifactStoreField, label: string, placeholder: string) => (
    <RuntimeField id={`runtime-${field}`} label={label}>
      <input
        id={`runtime-${field}`} className="admin-panel__input"
        value={draft[field]} placeholder={placeholder}
        onChange={(e) => change(field, e.target.value)}
      />
    </RuntimeField>
  );

  return (
    <RuntimeSettingsGroup
      title={t(locale, "Artifact store", "Artefaktspeicher")}
      purpose={t(locale, "Where large tool artifacts and outputs are kept. S3 and GCS need credentials or pod identity.",
        "Wo große Tool-Artefakte und Ausgaben liegen. S3 und GCS benötigen Zugangsdaten oder Pod-Identität.")}
    >
      <div className="admin-form-grid">
        <RuntimeField id="runtime-artifact_store_backend" label="Backend">
          <select
            id="runtime-artifact_store_backend"
            className="admin-panel__input"
            value={draft.artifact_store_backend}
            onChange={(e) => change("artifact_store_backend", e.target.value)}
          >
            <option value="filesystem">{t(locale, "File system", "Dateisystem")}</option>
            <option value="s3">Amazon S3</option>
            <option value="gcs">Google Cloud Storage</option>
          </select>
        </RuntimeField>
        {textField("artifact_store_bucket", "Bucket", "my-artifacts-bucket")}
        {textField("artifact_store_prefix", t(locale, "Prefix", "Präfix"), "artifacts")}
        {textField("artifact_store_s3_region", t(locale, "S3 region", "S3-Region"), "us-east-1")}
        {textField("artifact_store_s3_endpoint_url", t(locale, "S3 endpoint URL (for MinIO)", "S3-Endpunkt-URL (für MinIO)"),"https://minio.local:9000")}
      </div>
      {message ? (
        <div
          className={message.tone === "ok" ? "admin-panel__success" : "admin-panel__error"}
          role={message.tone === "ok" ? "status" : "alert"}
        >
          {message.text}
        </div>
      ) : null}
      <div className="admin-panel__form-actions">
        <button
          type="button"
          className="admin-panel__action-btn"
          disabled={saving}
          onClick={() => void save()}
        >
          {saving ? t(locale, "Saving…", "Wird gespeichert…") : t(locale, "Save artifact store", "Artefaktspeicher speichern")}
        </button>
      </div>
    </RuntimeSettingsGroup>
  );
}
