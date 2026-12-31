import { useEffect, useRef, useState, type ReactNode, type RefObject } from "react";
import { Virtuoso, type VirtuosoHandle } from "react-virtuoso";
import { DownArrowIcon } from "./composerIcons";
import { focusTimelineItem, useTimelineJumpTarget } from "./messageTimelineJump";

type TimelineContext = { footer?: ReactNode };

// Content that follows the last message inside the feed (a thread's live device job), so it sits right under the
// conversation instead of above the composer with the feed's empty height in between.
function TimelineFooter({ context }: { context?: TimelineContext }) {
  return context?.footer ? <>{context.footer}</> : null;
}

// Room above the first message, so it never starts flush under the chat header.
function TimelineHeader() {
  return <div className="workspace__feed-start" aria-hidden="true" />;
}

const TIMELINE_COMPONENTS = { Header: TimelineHeader, Footer: TimelineFooter };

const itemIdOf = (item: unknown) => (item as { id?: string | number } | undefined)?.id;

function scrollToItem(listRef: RefObject<VirtuosoHandle | null>, index: number, align: "start" | "end") {
  listRef.current?.scrollToIndex({ index, align, behavior: "auto" });
}

// Scrolls to the latest message on mount and, while the reader is at the bottom, on every new message. The returned
// ref tells whether the first of these jumps is done.
function useFollowLatest(
  listRef: RefObject<VirtuosoHandle | null>,
  itemCount: number,
  followKey: string | number | undefined,
  isAtBottom: boolean,
) {
  // Deliberately NOT using initialTopMostItemIndex: react-virtuoso gates the
  // whole list behind a chain of requestAnimationFrame ticks for it, and
  // frames never fire while the document is hidden (background tab,
  // embedded/headless view), leaving the feed permanently invisible. The
  // effect below scrolls to the latest message instead.
  const initialScrollDoneRef = useRef(false);

  useEffect(() => {
    if (!itemCount) {
      // Virtuoso is unmounted (empty state); the next mount positions again.
      initialScrollDoneRef.current = false;
      return;
    }
    if (initialScrollDoneRef.current && !isAtBottom) {
      return;
    }
    const frame = window.requestAnimationFrame(() => {
      scrollToItem(listRef, itemCount - 1, "end");
      initialScrollDoneRef.current = true;
    });
    return () => window.cancelAnimationFrame(frame);
  }, [followKey, isAtBottom, itemCount, listRef]);

  return initialScrollDoneRef;
}

function JumpButton({ target, onJump }: { target: "start" | "latest"; onJump: () => void }) {
  const label = target === "start" ? "Jump to start" : "Jump to latest";
  return (
    <button
      type="button"
      className={target === "start" ? "workspace__jump-start" : "workspace__jump-latest"}
      title={label}
      aria-label={label}
      onClick={onJump}
    >
      <DownArrowIcon />
    </button>
  );
}

function TimelineList<T>({
  items,
  listRef,
  footer,
  renderItem,
  onAtBottomChange,
  onAtTopChange,
  onStartReached,
}: {
  items: T[];
  listRef: RefObject<VirtuosoHandle>;
  footer?: ReactNode;
  renderItem: (item: T, index: number) => ReactNode;
  onAtBottomChange: (atBottom: boolean) => void;
  onAtTopChange: (atTop: boolean) => void;
  onStartReached: () => void;
}) {
  return (
    <Virtuoso
      ref={listRef}
      className="workspace__feed workspace__feed--virtualized"
      data={items}
      context={{ footer }}
      components={TIMELINE_COMPONENTS}
      computeItemKey={(index) => String(itemIdOf(items[index]) ?? index)}
      atBottomThreshold={24}
      atBottomStateChange={onAtBottomChange}
      atTopStateChange={onAtTopChange}
      startReached={onStartReached}
      followOutput={false}
      increaseViewportBy={{ top: 400, bottom: 800 }}
      // Apply ResizeObserver measurements synchronously instead of deferring
      // to an animation frame, because frames never fire while the document is hidden.
      skipAnimationFrameInResizeObserver
      itemContent={(index, item) => (
        <div className="message-stack__item" data-timeline-id={itemIdOf(item)}>{renderItem(item, index)}</div>
      )}
    />
  );
}

export function MessageTimeline<T>({
  items,
  followKey,
  onReachStart,
  renderItem,
  emptyState,
  footer,
}: {
  items: T[];
  followKey?: string | number;
  onReachStart?: () => void;
  renderItem: (item: T, index: number) => ReactNode;
  emptyState: ReactNode;
  footer?: ReactNode;
}) {
  const virtuosoRef = useRef<VirtuosoHandle>(null);
  const shellRef = useRef<HTMLDivElement | null>(null);
  useTimelineJumpTarget((itemId) => {
    const index = items.findIndex((item) => itemIdOf(item) === itemId);
    if (index < 0) return false;
    scrollToItem(virtuosoRef, index, "start");
    focusTimelineItem(shellRef.current, itemId);
    return true;
  });
  const [isAtBottom, setIsAtBottom] = useState(true);
  const [isAtTop, setIsAtTop] = useState(false);
  const initialScrollDoneRef = useFollowLatest(virtuosoRef, items.length, followKey, isAtBottom);
  // The list mounts scrolled to the top for an instant before the initial jump to the latest message; loading older
  // messages then would be spurious.
  const reachStart = () => {
    if (initialScrollDoneRef.current) onReachStart?.();
  };

  if (!items.length) {
    return <div className="workspace__feed">{emptyState}{footer}</div>;
  }
  return (
    <div className="workspace__feed-shell" ref={shellRef}>
      {!isAtTop ? <JumpButton target="start" onJump={() => scrollToItem(virtuosoRef, 0, "start")} /> : null}
      <TimelineList items={items} listRef={virtuosoRef} footer={footer} renderItem={renderItem}
        onAtBottomChange={setIsAtBottom} onAtTopChange={setIsAtTop} onStartReached={reachStart} />
      {!isAtBottom ? (
        <JumpButton target="latest" onJump={() => scrollToItem(virtuosoRef, items.length - 1, "end")} />
      ) : null}
    </div>
  );
}
