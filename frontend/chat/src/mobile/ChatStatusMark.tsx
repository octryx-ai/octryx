// A chat's status in a row: a shape of its own per status, and the status in words. Colour only repeats them.

import { useLocale } from "../i18n/index";
import { chatStatusText, chatStatusTone, type ChatStatus } from "./chatStatus";

const CIRCLE = "M12 3.5a8.5 8.5 0 1 0 0 17 8.5 8.5 0 0 0 0-17z";
const RING = "M12 6a6 6 0 1 0 0 12 6 6 0 0 0 0-12z";

const SHAPES: Record<ChatStatus, string> = {
  running: "M12 3.5A8.5 8.5 0 1 1 3.5 12M12 7.5V12l3 2",
  helpers: "M12 3.5A8.5 8.5 0 1 1 3.5 12M8.5 12h.01M12 12h.01M15.5 12h.01",
  approval: "M12 4l9 15.5H3zM12 10v4.5M12 17h.01",
  answer: "M20 14.5a2 2 0 0 1-2 2H9l-4.5 3.5V6.5a2 2 0 0 1 2-2H18a2 2 0 0 1 2 2zM12 7.5v3.5M12 13.5h.01",
  failed: `${CIRCLE}M9 9l6 6M15 9l-6 6`,
  interrupted: `${CIRCLE}M8 12h8`,
  checked: "M8.5 3.5h7l5 5v7l-5 5h-7l-5-5v-7zM12 8v5M12 16h.01",
  stopped: "M6.5 6.5h11v11h-11z",
  done: "M5 12.5l4.5 4.5L19 7.5",
  archived: "M4 5h16v4H4zM5.5 9v10h13V9M10 13h4",
  ready: RING,
  offline: `${RING}M5 19L19 5`,
  unknown: "M9 9a3 3 0 1 1 4.5 2.6c-1 .6-1.5 1.2-1.5 2.4M12 17.5h.01",
};

export function ChatStatusMark({ status }: { status: ChatStatus }) {
  return (
    <svg
      className={`m-chat-mark m-chat-tone-${chatStatusTone(status)}`}
      width={20}
      height={20}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth={2}
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
      focusable="false"
    >
      <path d={SHAPES[status]} />
    </svg>
  );
}

export function ChatStatusText({ status }: { status: ChatStatus }) {
  const locale = useLocale();
  return (
    <span className={`m-chat-status m-chat-tone-${chatStatusTone(status)}`} data-testid="m-chat-status">
      {chatStatusText(locale, status)}
    </span>
  );
}
