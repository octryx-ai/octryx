import { useState } from "react";
import { text, useLocale } from "../../../i18n/index";
import { KnowledgeFeedbackPanel } from "./KnowledgeFeedbackPanel";

/** Answer feedback, folded: its tables are loaded on the first opening and then stay. */
export function KnowledgeMemoryFeedback({ workspaceId }: { workspaceId: string }) {
  const locale = useLocale();
  const [opened, setOpened] = useState(false);
  return (
    <details className="knowledge-memory__feedback" data-testid="memory-feedback"
      onToggle={(event) => { if (event.currentTarget.open) setOpened(true); }}>
      <summary>{text(locale, "Answer feedback", "Antwort-Feedback")}</summary>
      {opened ? <KnowledgeFeedbackPanel workspaceId={workspaceId} /> : null}
    </details>
  );
}
