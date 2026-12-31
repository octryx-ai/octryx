// Engineering knowledge packs: the manifest view of a pack version and its blockers.
import { useState } from "react";
import { text as t, useLocale } from "../../i18n/index";
import type { EngineeringKnowledgePackVersion } from "../types/engineeringKnowledgeTypes";

function downloadJson(json: string, fileName: string) {
  const blob = new Blob([json], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = fileName;
  a.click();
  URL.revokeObjectURL(url);
}

function ManifestJson({ json, fileName }: { json: string; fileName: string }) {
  const locale = useLocale();
  return (
    <>
      <pre
        style={{
          background: "rgba(0,0,0,0.25)",
          border: "1px solid var(--border-soft)",
          borderRadius: "var(--ds-radius-md)",
          padding: "0.6rem 0.8rem",
          fontSize: "var(--ds-text-2xs)",
          fontFamily: "monospace",
          color: "var(--text-secondary)",
          maxHeight: "300px",
          overflowY: "auto",
          margin: 0,
          whiteSpace: "pre-wrap",
          wordBreak: "break-all",
        }}
      >
        {json}
      </pre>
      <div style={{ display: "flex", gap: "0.4rem", marginTop: "0.4rem" }}>
        <button
          type="button"
          className="admin-panel__action-btn"
          style={{ fontSize: "var(--ds-text-2xs)" }}
          onClick={() => downloadJson(json, fileName)}
        >
          {t(locale, "Download JSON", "JSON herunterladen")}
        </button>
        <button
          type="button"
          className="admin-panel__action-btn"
          style={{ fontSize: "var(--ds-text-2xs)" }}
          onClick={() => {
            navigator.clipboard.writeText(json).catch(() => null);
          }}
        >
          {t(locale, "Copy", "Kopieren")}
        </button>
      </div>
    </>
  );
}

export function ManifestView({
  manifest,
  packKey,
  version,
}: {
  manifest: EngineeringKnowledgePackVersion["manifest"];
  packKey: string;
  version: number;
}) {
  const locale = useLocale();
  const [open, setOpen] = useState(false);
  if (!manifest) return null;
  const json = JSON.stringify(manifest, null, 2);
  return (
    <div style={{ marginTop: "0.5rem" }}>
      <div
        style={{
          display: "flex",
          alignItems: "center",
          justifyContent: "space-between",
          marginBottom: "0.35rem",
        }}
      >
        <span style={{ fontSize: "var(--ds-text-xs)", color: "var(--text-muted)" }}>
          Manifest · {(json.length / 1024).toFixed(1)} KB
        </span>
        <button
          type="button"
          onClick={() => setOpen((o) => !o)}
          style={{
            background: "none",
            border: "1px solid var(--border-soft)",
            borderRadius: "var(--ds-radius-sm)",
            padding: "0.15rem 0.5rem",
            fontSize: "var(--ds-text-2xs)",
            color: "var(--text-muted)",
            cursor: "pointer",
          }}
        >
          {open ? t(locale, "Hide", "Ausblenden") : t(locale, "View JSON", "JSON anzeigen")}
        </button>
      </div>
      {open && (
        <ManifestJson json={json} fileName={`${packKey}-v${version}-manifest.json`} />
      )}
    </div>
  );
}

export function BlockersList({
  blockers,
}: {
  blockers: Array<{ code?: string; message?: string }>;
}) {
  const locale = useLocale();
  if (!blockers.length) return null;
  return (
    <div style={{ marginTop: "0.5rem" }}>
      {blockers.map((b, i) => (
        <div
          key={i}
          style={{ fontSize: "var(--ds-text-xs)", color: "var(--status-error)", padding: "0.2rem 0" }}
        >
          {b.code ? (
            <span style={{ fontFamily: "monospace", marginRight: "0.4rem" }}>
              [{b.code}]
            </span>
          ) : null}
          {b.message ?? t(locale, "Quality gate blocked", "Qualitätsprüfung blockiert")}
        </div>
      ))}
    </div>
  );
}
