import { useState } from "react";

import type { TranscriptItem } from "../../features/transcripts/transcriptModel";
import { TranscriptViewer } from "./TranscriptViewer";

export function useTranscriptViewer(items: TranscriptItem[]) {
  const [open, setOpen] = useState(false);
  return {
    available: items.length > 0,
    open: () => setOpen(true),
    viewer: open && items.length ? <TranscriptViewer items={items} onClose={() => setOpen(false)} /> : null,
  };
}
