import { ActionMenu } from "../../features/workflowSurfaces/ActionMenu";
import { useConfirmAction, type ConfirmRequest } from "../../features/confirm/useConfirmAction";
import { text, useLocale, type Locale } from "../../i18n/index";
import { detailText } from "./codingDetailGerman";
import { sessionsText } from "./codingSessionsGerman";
import type { CodingSessionSummary } from "./codingTypes";
import type { CodingNextAction, CodingSectionKey } from "./codingSessionSteps";

type CodingSessionHeaderProps = {
  session: CodingSessionSummary;
  nextAction: CodingNextAction;
  canStartAgent: boolean;
  startReason: string;
  startingAgent: boolean;
  onStartAgent: () => void;
  onRestartAgent: () => void;
  onOpenSection: (section: CodingSectionKey) => void;
};

function NextActionControl({ nextAction, onOpenSection }: Pick<CodingSessionHeaderProps, "nextAction" | "onOpenSection">) {
  const locale = useLocale();
  if (nextAction?.kind === "link") {
    return (
      <a className="work-area__button work-area__button--primary" href={nextAction.href}
        {...(nextAction.external ? { target: "_blank", rel: "noreferrer" } : {})}>
        {detailText(locale, nextAction.label)}
      </a>
    );
  }
  if (nextAction?.kind === "section") {
    return (
      <button type="button" className="work-area__button work-area__button--primary" onClick={() => onOpenSection(nextAction.section)}>
        {detailText(locale, nextAction.label)}
      </button>
    );
  }
  return null;
}

function restartRequest(locale: Locale, name: string, onRestartAgent: () => void): ConfirmRequest {
  return {
    title: text(locale, `Restart ${name} from scratch?`, `${name} von vorn beginnen?`),
    body: text(locale, "The current result is declined and stays as audit evidence. A fresh run starts from the approved plan.",
      "Das aktuelle Ergebnis wird verworfen und bleibt als Audit-Nachweis erhalten. Ein neuer Lauf startet mit dem freigegebenen Plan."),
    confirmLabel: text(locale, `Restart ${name}`, `${name} neu starten`),
    tone: "danger",
    run: async () => onRestartAgent(),
    done: text(locale, `${name} restarts from scratch.`, `${name} beginnt von vorn.`),
  };
}

function StartAgentButton({ session, nextAction, canStartAgent, startReason, startingAgent, onStartAgent }: CodingSessionHeaderProps) {
  const locale = useLocale();
  const startIsNext = nextAction?.kind === "start";
  const startLabel = startingAgent ? "Starting..." : session.latestAgentSession ? "Start another run" : "Start agent";
  return (
    <button
      type="button"
      className={`work-area__button${startIsNext ? " work-area__button--primary" : ""}`}
      onClick={onStartAgent}
      disabled={!canStartAgent || startingAgent}
      title={!canStartAgent && startReason ? detailText(locale, startReason) : undefined}
    >
      {detailText(locale, startLabel)}
    </button>
  );
}

// The top of a Coding session: work item key and title, one state word, the next action as the
// one primary control, Open Work Item, Start agent (neutral unless it is the next action, with its reason while it
// waits) and "Restart from scratch" last in the ⋯ menu, confirmed by the session's name.
export function CodingSessionHeader(props: CodingSessionHeaderProps) {
  const { session, nextAction, canStartAgent, startReason, startingAgent, onRestartAgent, onOpenSection } = props;
  const locale = useLocale();
  const { ask, dialog, notice } = useConfirmAction();
  const agent = session.latestAgentSession;
  const completed = session.state === "completed";
  const name = session.sourceKey;
  return (
    <header className="coding-detail__header">
      <div>
        <div className="work-area__eyebrow">{detailText(locale, "Coding session")}</div>
        <h2>
          {session.sourceKey} <span className="coding-detail__title">{session.title}</span>
        </h2>
        <span className={`work-badge work-badge--${session.tone}`}>{sessionsText(locale, session.statusLabel)}</span>
        {notice ? <p className="coding-detail__notice" role="status">{notice}</p> : null}
      </div>
      <div className="coding-detail__header-actions">
        <NextActionControl nextAction={nextAction} onOpenSection={onOpenSection} />
        <a className="work-area__button" href={`/chat?area=work&work_item_id=${encodeURIComponent(session.id)}`}>
          {detailText(locale, "Open Work Item")}
        </a>
        {agent && nextAction?.kind !== "link" ? (
          <a className="work-area__button" href={agent.chat_url}>{detailText(locale, "Open task chat")}</a>
        ) : null}
        {/* A completed session starts nothing more: no disabled Start agent with "The session is complete." */}
        {completed ? null : <StartAgentButton {...props} />}
        {agent ? (
          <ActionMenu
            row={{ objectName: name }}
            buttonClassName="work-area__button"
            items={[{ label: detailText(locale, "Restart from scratch"), danger: true, disabled: !canStartAgent || startingAgent,
              onSelect: () => ask(restartRequest(locale, name, onRestartAgent)) }]}
          />
        ) : null}
        {!completed && !canStartAgent && startReason ? (
          <span className="coding-detail__hint">{detailText(locale, startReason)}</span>
        ) : null}
      </div>
      {dialog}
    </header>
  );
}
