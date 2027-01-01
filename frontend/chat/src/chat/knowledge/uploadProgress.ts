import type { StatusTone } from "../../layout/StatusLabel";
import type { UploadResult } from "../../features/workspaceKnowledge/workspaceKnowledgeTypes";

export type IngestionStage = "processing" | "processed" | "indexed" | "not_current";

export type UploadProgress = {
  sourceId: string;
  revisionId: string;
  title: string;
  ordinal: number;
  stage: IngestionStage;
  // Automatic checks ended before the revision was indexed.
  paused: boolean;
  problem: { kind: "missing" } | { kind: "request"; detail: string } | null;
};

export const STAGE_LABEL: Record<IngestionStage, string> = {
  processing: "Processing",
  processed: "Waiting for the index",
  indexed: "Searchable",
  not_current: "Not current",
};

export const STAGE_TONE: Record<IngestionStage, StatusTone> = {
  processing: "info",
  processed: "info",
  indexed: "success",
  not_current: "attention",
};

export const STAGE_TEXT: Record<IngestionStage, string> = {
  processing: "The document is being processed. It is not searchable yet.",
  processed: "The passages are ready and wait for the index. The document is not searchable yet.",
  indexed: "Indexing is complete. The document is searchable.",
  not_current: "This revision was replaced or removed. Open the document to see its revisions.",
};

export function stageOfUpload(result: Pick<UploadResult, "projection" | "span_count">): IngestionStage {
  return result.projection !== "parsing" && result.span_count > 0 ? "processed" : "processing";
}

export function stageOfRevision(revision: { state: string; span_count: number }): IngestionStage {
  if (revision.state === "projected") return "indexed";
  if (revision.state === "superseded" || revision.state === "tombstoned") return "not_current";
  return revision.span_count > 0 ? "processed" : "processing";
}

export const isSettled = (stage: IngestionStage) => stage === "indexed" || stage === "not_current";

export function startProgress(result: UploadResult, title: string): UploadProgress {
  return {
    sourceId: result.source_id, revisionId: result.revision_id, title, ordinal: result.revision_ordinal,
    stage: stageOfUpload(result), paused: false, problem: null,
  };
}

export type UploadStep = { label: string; state: "done" | "current" | "waiting" };

export function uploadSteps(stage: IngestionStage): UploadStep[] {
  const done = stage === "indexed" ? 3 : stage === "processed" ? 2 : 1;
  return ["Uploaded", "Processed", "Indexed"].map((label, index) => ({
    label, state: index < done ? "done" : index === done ? "current" : "waiting",
  }));
}
