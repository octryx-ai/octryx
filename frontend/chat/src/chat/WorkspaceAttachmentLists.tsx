// The chat's attachments above the file tree: results and inputs, most recent first.
import { useState } from "react";

import type { ToolArtifact } from "../chatThreadTypes";
import type { WorkspaceFileEntry } from "../chatWorkspaceTypes";
import type { ListSpec } from "../foundry/contracts";
import { StandardList } from "../foundry/StandardList";
import { useLocale } from "../i18n/index";
import { chatDateTimeText } from "./chatTimeText";
import { attachmentTime, splitAttachments, type OriginFileEntry } from "./workspaceFileOrigins";
import { asArtifact, humanSize, workspaceFileTypeLabel } from "./workspaceSidePanelHelpers";

const COLLAPSED_ROWS = 5;

type AttachmentActions = {
  selectedPreviewPath: string;
  onSelectPreviewFile: (entry: WorkspaceFileEntry) => void;
  onOpenArtifact: (artifact: ToolArtifact) => void;
};

function FileCell({ file, selectedPreviewPath, onSelectPreviewFile, onOpenArtifact }: AttachmentActions & { file: OriginFileEntry }) {
  const open = () => onOpenArtifact(asArtifact(file));
  return (
    <div className="chat20-files__file">
      <div className="chat20-files__copy">
        <button type="button" className="chat20-files__name" title={file.path} disabled={!file.url}
          aria-current={selectedPreviewPath === file.relativePath ? "true" : undefined}
          onClick={() => onSelectPreviewFile(file)} onDoubleClick={open}>
          {file.name}
        </button>
        <span className="chat20-files__meta">
          {[workspaceFileTypeLabel(file.name), humanSize(file.sizeBytes)].filter(Boolean).join(" · ")}
        </span>
      </div>
      {file.url ? (
        <button type="button" className="ds-btn ds-btn--sm ds-btn--ghost" aria-label={`Open ${file.name}`} onClick={open}>
          Open
        </button>
      ) : null}
    </div>
  );
}

function OriginCell({ file }: { file: OriginFileEntry }) {
  const at = attachmentTime(file);
  const shown = chatDateTimeText(useLocale(), at);
  return (
    <div className="chat20-files__copy">
      <span className="chat20-files__origin">{file.origin?.label || file.toolName}</span>
      {at && shown ? <time className="chat20-files__time" dateTime={at}>{shown}</time> : null}
    </div>
  );
}

function AttachmentList({ title, files, ...actions }: AttachmentActions & { title: string; files: OriginFileEntry[] }) {
  const [showAll, setShowAll] = useState(false);
  if (!files.length) return null;
  const noun = title.toLowerCase();
  const spec: ListSpec<OriginFileEntry> = {
    title, empty: `No ${noun}.`, keyOf: (file) => file.path,
    columns: [
      { id: "file", label: "File", cell: (file) => <FileCell file={file} {...actions} /> },
      { id: "origin", label: "From", cell: (file) => <OriginCell file={file} /> },
    ],
  };
  return (
    <div className="chat20-files__group">
      <StandardList spec={spec} rows={showAll ? files : files.slice(0, COLLAPSED_ROWS)} />
      {files.length > COLLAPSED_ROWS ? (
        <button type="button" className="ds-btn ds-btn--sm ds-btn--ghost chat20-files__more" aria-expanded={showAll}
          onClick={() => setShowAll((current) => !current)}>
          {showAll ? `Show recent ${noun}` : `Show all ${files.length} ${noun}`}
        </button>
      ) : null}
    </div>
  );
}

export function WorkspaceAttachmentLists({ files, ...actions }: AttachmentActions & { files: OriginFileEntry[] }) {
  const { inputs, results, unknown } = splitAttachments(files);
  if (!inputs.length && !results.length && !unknown.length) return null;
  return (
    <div className="chat20-files">
      <AttachmentList title="Results" files={results} {...actions} />
      <AttachmentList title="Inputs" files={inputs} {...actions} />
      <AttachmentList title="Files of unknown origin" files={unknown} {...actions} />
      <h3 className="chat20-files__heading">All files</h3>
    </div>
  );
}
