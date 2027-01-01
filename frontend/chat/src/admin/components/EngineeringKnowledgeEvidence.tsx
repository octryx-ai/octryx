// Engineering knowledge packs: evidence lists, the source evidence table and the review of a retrievable item.
import { text as t, useLocale } from "../../i18n/index";
import { codeText } from "./engineeringKnowledgeCodeText";
import type { EngineeringKnowledgeItem, EngineeringKnowledgeSource } from "../types/engineeringKnowledgeTypes";

type EvidenceRecord = {
  source_key?: string;
  title?: string;
  source_uri?: string;
  source_type?: string;
  trust_tier?: string;
  checksum?: string;
  raw_archive_path?: string;
  parsed_archive_path?: string;
  evidence_archive_path?: string;
  fetch_status?: string;
  freshness_status?: string;
};

function EvidenceEntry({ evidence }: { evidence: EvidenceRecord }) {
  const locale = useLocale();
  return (
    <div
      style={{
        borderLeft: "2px solid var(--border-soft)",
        paddingLeft: "0.5rem",
      }}
    >
      <div>
        <span style={{ fontFamily: "monospace" }}>
          {evidence.source_key ?? t(locale, "source", "Quelle")}
        </span>
        {" · "}
        {evidence.trust_tier ? codeText(locale, evidence.trust_tier) : t(locale, "unknown", "unbekannt")}
        {evidence.source_type ? ` · ${evidence.source_type}` : ""}
        {evidence.fetch_status ? ` · ${evidence.fetch_status}` : ""}
        {evidence.freshness_status
          ? ` · ${evidence.freshness_status}`
          : ""}
      </div>
      {evidence.title && <div>{evidence.title}</div>}
      {evidence.source_uri && (
        <div style={{ wordBreak: "break-all", color: "var(--text-muted)" }}>
          URI: {evidence.source_uri}
        </div>
      )}
      {(evidence.evidence_archive_path ||
        evidence.raw_archive_path ||
        evidence.parsed_archive_path) && (
        <div style={{ wordBreak: "break-all", color: "var(--text-muted)" }}>
          {t(locale, "Archive:", "Archiv:")}{" "}
          {evidence.evidence_archive_path ??
            evidence.parsed_archive_path ??
            evidence.raw_archive_path}
        </div>
      )}
      {evidence.checksum && (
        <div style={{ wordBreak: "break-all", color: "var(--text-muted)" }}>
          {t(locale, "Checksum: ", "Prüfsumme: ")}{evidence.checksum}
        </div>
      )}
    </div>
  );
}

function EvidenceList({ value }: { value: unknown }) {
  const locale = useLocale();
  if (!Array.isArray(value) || value.length === 0) {
    return <span style={{ color: "var(--status-error)" }}>{t(locale, "missing", "fehlt")}</span>;
  }
  return (
    <div style={{ display: "grid", gap: "0.35rem" }}>
      {value.map((item, index) => (
        <EvidenceEntry key={index} evidence={item as EvidenceRecord} />
      ))}
    </div>
  );
}

export function SourceEvidenceTable({
  sources,
}: {
  sources: EngineeringKnowledgeSource[];
}) {
  const locale = useLocale();
  if (sources.length === 0) {
    return (
      <div style={{ fontSize: "var(--ds-text-xs)", color: "var(--status-error)" }}>
        {t(locale, "No pack-level source evidence is attached to this version.", "Dieser Version sind keine Quellennachweise auf Paketebene beigefügt.")}
      </div>
    );
  }
  return (
    <div style={{ display: "grid", gap: "0.45rem" }}>
      {sources.map((source) => (
        <details
          key={source.id}
          style={{ fontSize: "var(--ds-text-xs)", color: "var(--text-secondary)" }}
        >
          <summary>
            <span style={{ fontFamily: "monospace" }}>{source.source_key}</span>
            {" · "}
            {source.trust_tier} · {source.fetch_status} ·{" "}
            {source.freshness_status}
          </summary>
          <div
            style={{
              marginTop: "0.35rem",
              display: "grid",
              gap: "0.2rem",
              color: "var(--text-muted)",
            }}
          >
            <div>{source.title}</div>
            <div style={{ wordBreak: "break-all" }}>
              URI: {source.source_uri}
            </div>
            <div style={{ wordBreak: "break-all" }}>
              {t(locale, "Evidence archive: ", "Nachweisarchiv: ")}{source.evidence_archive_path ?? "—"}
            </div>
            <div style={{ wordBreak: "break-all" }}>
              {t(locale, "Raw archive: ", "Rohdatenarchiv: ")}{source.raw_archive_path ?? "—"}
            </div>
            <div style={{ wordBreak: "break-all" }}>
              {t(locale, "Parsed archive: ", "Archiv der ausgewerteten Daten: ")}{source.parsed_archive_path ?? "—"}
            </div>
            <div style={{ wordBreak: "break-all" }}>
              {t(locale, "Checksum: ", "Prüfsumme: ")}{source.checksum ?? "—"}
            </div>
          </div>
        </details>
      ))}
    </div>
  );
}

export function RetrievableItemReview({ item }: { item: EngineeringKnowledgeItem }) {
  const locale = useLocale();
  return (
    <details
      style={{
        border: "1px solid var(--border-soft)",
        borderRadius: "var(--ds-radius-md)",
        padding: "0.5rem 0.6rem",
        fontSize: "var(--ds-text-xs)",
        color: "var(--text-secondary)",
      }}
    >
      <summary>
        <strong>{item.title}</strong>
        <span style={{ color: "var(--text-muted)" }}>
          {" "}
          {t(locale, "· rank ", "· Rang ")}{item.retrieval_rank} ·{" "}
          {item.evidence_status ?? t(locale, "unknown evidence", "Nachweis unbekannt")}
        </span>
      </summary>
      {item.summary && (
        <div style={{ marginTop: "0.45rem", color: "var(--text-muted)" }}>
          {item.summary}
        </div>
      )}
      <div style={{ marginTop: "0.45rem" }}>
        <p className="user-edit-panel__section-label">{t(locale, "Evidence", "Nachweise")}</p>
        <EvidenceList value={item.evidence ?? item.metadata?.evidence} />
      </div>
      <div style={{ marginTop: "0.45rem" }}>
        <p className="user-edit-panel__section-label">{t(locale, "Content Preview", "Inhaltsvorschau")}</p>
        <pre
          style={{
            whiteSpace: "pre-wrap",
            margin: 0,
            color: "var(--text-muted)",
            fontFamily: "inherit",
          }}
        >
          {item.content || item.content_preview || "—"}
        </pre>
      </div>
      {Object.keys(item.metadata || {}).length > 0 && (
        <details style={{ marginTop: "0.45rem" }}>
          <summary>{t(locale, "Metadata JSON", "Metadaten (JSON)")}</summary>
          <pre
            style={{
              whiteSpace: "pre-wrap",
              fontSize: "var(--ds-text-2xs)",
              color: "var(--text-muted)",
            }}
          >
            {JSON.stringify(item.metadata, null, 2)}
          </pre>
        </details>
      )}
    </details>
  );
}
