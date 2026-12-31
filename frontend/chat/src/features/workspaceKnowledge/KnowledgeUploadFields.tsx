import { text, useLocale } from "../../i18n/index";
import { useState } from "react";
import {
  ACCEPT_ATTRIBUTE,
  acceptedFormatsSummary,
  checkUploadFile,
  formatBytes,
  processingSteps,
} from "./knowledgeUploadPolicy";
import type { ChosenUpload } from "./knowledgeUploadPolicy";
import "./knowledge-upload.css";

// A labelled, styled file picker that refuses unaccepted types and oversized files before upload.
export function KnowledgeFileField({ id, chosen, onChange }: {
  id: string;
  chosen: ChosenUpload | null;
  onChange: (chosen: ChosenUpload | null) => void;
}) {
  const locale = useLocale();
  const [invalid, setInvalid] = useState<File | null>(null);
  const problem = invalid && checkUploadFile(invalid.name, invalid.size, locale);
  const pick = (file: File | null) => {
    if (!file) { setInvalid(null); onChange(null); return; }
    const check = checkUploadFile(file.name, file.size);
    if (!check.ok) { setInvalid(file); onChange(null); return; }
    setInvalid(null);
    onChange({ file, format: check.format });
  };
  return (
    <div className="knowledge-upload__file">
      <label htmlFor={id} className="knowledge-upload__label">{text(locale, "Document", "Dokument")}</label>
      <input id={id} type="file" accept={ACCEPT_ATTRIBUTE} className="knowledge-upload__input"
        aria-describedby={`${id}-limits`} onChange={(event) => pick(event.target.files?.[0] ?? null)} />
      {chosen ? (
        <span className="knowledge-upload__chosen">
          {chosen.format.extension === "txt" ? text(locale, chosen.format.label, "Klartext") : chosen.format.label} · {formatBytes(chosen.file.size)}
        </span>
      ) : null}
      {problem && !problem.ok ? <p className="knowledge-upload__problem" role="alert">{problem.reason}</p> : null}
    </div>
  );
}

// Accepted formats and their limits, stated from the backend bounds, as the file field's one helper line (
// re-check). Which extensions each group takes is the line's tooltip; what happens after the upload
// (stored, parsed, indexed) is in the Documents help, here only for assistive technology.
export function KnowledgeUploadGuide({ id, chosen }: { id: string; chosen: ChosenUpload | null }) {
  const locale = useLocale();
  const groups = acceptedFormatsSummary();
  return (
    <div id={`${id}-limits`} className="knowledge-upload__guide">
      <span className="knowledge-upload__formats" data-testid="knowledge-upload-limits"
        title={groups.map((group) => `${group.kind === "document" ? text(locale, "PDF, Office and HTML", "PDF, Office und HTML") : "Text"}: ${group.extensions.join(", ")}`).join("\n")}>
        {groups.map((group) => `${group.kind === "document" ? text(locale, "PDF, Office and HTML", "PDF, Office und HTML") : "Text"} ${text(locale, "up to", "bis")} ${formatBytes(group.maxBytes)}`).join(" · ")}
      </span>
      <span className="ds-sr-only">{processingSteps(chosen?.format.kind ?? null, locale).join(" ")}</span>
    </div>
  );
}
