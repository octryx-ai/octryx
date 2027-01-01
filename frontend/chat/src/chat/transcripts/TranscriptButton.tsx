import type { TranscriptFilter } from "../../features/transcripts/transcriptModel";
import { text, useLocale } from "../../i18n/index";
import { useTranscriptItems } from "./useTranscriptItems";
import { useTranscriptViewer } from "./useTranscriptViewer";

export function TranscriptIcon() {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      <path d="M5.5 3.5h6l3 3v10h-9z" />
      <path d="M11.5 3.5v3h3" />
      <path d="M7.5 10h5M7.5 12.5h5M7.5 15h3" />
    </svg>
  );
}

export function TranscriptLink({ projectId, filter, testId = "transcript-link" }: {
  projectId: string | null | undefined;
  filter: TranscriptFilter;
  testId?: string;
}) {
  const locale = useLocale();
  const items = useTranscriptItems(projectId, [filter]);
  const { available, open, viewer } = useTranscriptViewer(items);
  if (!available) return null;
  return (
    <>
      <button type="button" className="ds-link-button transcript-link" data-testid={testId} onClick={open}>
        <TranscriptIcon />
        <span>{text(locale, "Transcript", "Transkript")}</span>
      </button>
      {viewer}
    </>
  );
}
