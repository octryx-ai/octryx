// What a thread bulk action did (or, for a preview, would do), shared by the requests and their texts.

export type ThreadBulkSkipReason = "running" | "not_found" | "failed";

export type ThreadBulkResult = {
  affectedIds: string[];
  skipped: Array<{ id: string; reason: ThreadBulkSkipReason }>;
  running: number;
  subChats: number;
  byProject: Array<{ projectId: string; projectName: string; count: number }>;
};
