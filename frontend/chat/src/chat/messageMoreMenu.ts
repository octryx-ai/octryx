import { DEFAULT_LOCALE, text, type Locale } from "../i18n/index";

// The "⋯" menu of an assistant message: the message itself shows only Copy and Retry; Prompt
// (retry the preceding prompt), Read aloud, and the diagnostics Think, Perf and Trace move into this menu. Nothing
// is removed: every entry calls the same handler the separate buttons called before.
export type MessageMenuItem = {
  label: string;
  onSelect: () => void;
  disabled?: boolean;
  checked?: boolean;
};

export type MessageMenuInput = {
  retryPrompt?: string | null;
  retrying: boolean;
  actionsDisabled: boolean;
  triggerRetryPrompt: () => Promise<void>;
  speaking: boolean;
  toggleSpeak: () => void;
  hasTurnTrace: boolean;
  thinkingOpen: boolean;
  thinkingLoading: boolean;
  toggleThinking: () => Promise<void>;
  performanceOpen: boolean;
  performanceLoading: boolean;
  togglePerformance: () => Promise<void>;
  traceLoading: boolean;
  openTrace: () => Promise<void>;
};

/** The entries of an assistant message's "⋯" menu, in a fixed order; diagnostics only when the turn has a trace. */
export function assistantMessageMenuItems(input: MessageMenuInput, locale: Locale = DEFAULT_LOCALE): MessageMenuItem[] {
  const t = (english: string, german: string) => text(locale, english, german);
  const items: MessageMenuItem[] = [];
  if (input.retryPrompt) {
    items.push({
      label: input.retrying ? t("Retrying…", "Wird wiederholt…") : t("Retry the preceding prompt", "Vorherige Eingabe wiederholen"),
      disabled: input.actionsDisabled || input.retrying,
      onSelect: () => void input.triggerRetryPrompt(),
    });
  }
  items.push({ label: input.speaking ? t("Stop reading", "Vorlesen beenden") : t("Read aloud", "Vorlesen"), onSelect: input.toggleSpeak });
  if (input.hasTurnTrace) {
    items.push(
      {
        label: input.thinkingLoading ? t("Loading thinking…", "Denkschritte werden geladen…") : t("Thinking details", "Denkschritte"),
        disabled: input.thinkingLoading,
        checked: input.thinkingOpen,
        onSelect: () => void input.toggleThinking(),
      },
      {
        label: input.performanceLoading ? t("Loading performance…", "Leistungsdaten werden geladen…") : t("Performance details", "Leistungsdaten"),
        disabled: input.performanceLoading,
        checked: input.performanceOpen,
        onSelect: () => void input.togglePerformance(),
      },
      {
        label: input.traceLoading ? t("Loading trace…", "Trace wird geladen…") : t("Open trace", "Trace öffnen"),
        disabled: input.traceLoading,
        onSelect: () => void input.openTrace(),
      },
    );
  }
  return items;
}
