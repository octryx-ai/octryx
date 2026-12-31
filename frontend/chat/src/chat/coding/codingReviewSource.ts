// The source a review event really captured: real code, an empty file, or nothing. Generated text is never source.
import type { WorkCodingReviewEvent } from "../work/workCodingReviewTypes";
import { recordValue } from "./codingSessionValues";

export type CapturedSource =
  | { state: "captured"; content: string }
  | { state: "missing" };

const MISSING_SOURCE: CapturedSource = { state: "missing" };

// The API stores blank text as null, so an empty file is recorded in the event metadata.
const SOURCE_STATE_KEY = "original_content_state";
const EMPTY_SOURCE = "empty";

// Earlier versions saved this generated text as original_content when no source was captured.
const LEGACY_FIELD_PREFIXES = ["// Work item: ", "// Repository: ", "// Branch: "];
const LEGACY_ENDING = [
  "",
  "// No captured source snapshot is attached yet.",
  "// Reviewer feedback saved here is persisted as agent feedback context.",
];

// Only the complete generated text for this file matches; code that merely contains or quotes it is real source.
export function isLegacySourcePlaceholder(content: string, filePath: string): boolean {
  const [target, ...rest] = content.split("\n");
  const fields = rest.slice(0, LEGACY_FIELD_PREFIXES.length);
  const ending = rest.slice(LEGACY_FIELD_PREFIXES.length);
  return target === `// Review target: ${filePath}`
    && LEGACY_FIELD_PREFIXES.every((prefix, index) => fields[index]?.startsWith(prefix))
    && ending.length === LEGACY_ENDING.length
    && LEGACY_ENDING.every((line, index) => ending[index] === line);
}

export function capturedSourceOf(event: WorkCodingReviewEvent): CapturedSource {
  const content = event.original_content;
  if (typeof content === "string") {
    return isLegacySourcePlaceholder(content, event.file_path) ? MISSING_SOURCE : { state: "captured", content };
  }
  return recordValue(event.metadata)?.[SOURCE_STATE_KEY] === EMPTY_SOURCE ? { state: "captured", content: "" } : MISSING_SOURCE;
}

// Events arrive oldest first. Events without source are skipped, so they never hide an earlier real capture.
export function latestCapturedSource(fileEvents: WorkCodingReviewEvent[]): CapturedSource {
  for (const event of [...fileEvents].reverse()) {
    const source = capturedSourceOf(event);
    if (source.state === "captured") return source;
  }
  return MISSING_SOURCE;
}

export function sourceEvidence(source: CapturedSource): { original_content: string | null; metadata: Record<string, string> } {
  if (source.state === "missing") return { original_content: null, metadata: {} };
  return {
    original_content: source.content,
    metadata: source.content === "" ? { [SOURCE_STATE_KEY]: EMPTY_SOURCE } : {},
  };
}

export function withoutLegacyPlaceholder(event: WorkCodingReviewEvent): WorkCodingReviewEvent {
  return event.original_content && isLegacySourcePlaceholder(event.original_content, event.file_path)
    ? { ...event, original_content: null }
    : event;
}
