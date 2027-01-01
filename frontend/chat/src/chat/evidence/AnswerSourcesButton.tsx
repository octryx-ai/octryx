import { useCallback, useEffect, useId, useLayoutEffect, useRef, useState } from "react";
import { citationMarkerTarget } from "../../features/evidence/answerSourceLinks";
import { AnswerSourcesDrawer } from "./AnswerSourcesDrawer";
import { collectCitations } from "./citationRows";
import type { CitationOverview } from "./citationRows";
import "./answer-sources.css";

const EMPTY: CitationOverview = { rows: [], excluded: 0, truncated: false };

const messageRowOf = (node: HTMLElement | null) => node?.closest("article.message-row") ?? null;
const answerBodyOf = (node: HTMLElement | null) => messageRowOf(node)?.querySelector(".message-bubble");

/** The sources one answer cites, read from its rendered links, and the state of the drawer that lists them. */
function useAnswerSources(contentKey: string) {
  // The chip, or (quiet with nothing cited) a hidden anchor that still finds the message to count its links.
  const button = useRef<HTMLElement | null>(null);
  const anchor = useCallback((node: HTMLElement | null) => { button.current = node; }, []);
  const dialog = useRef<HTMLDialogElement>(null);
  const [overview, setOverview] = useState<CitationOverview>(EMPTY);
  const [open, setOpen] = useState(false);
  // A source marker ([n]) in the answer opens this panel on its source instead of leaving the chat.
  const [focusUrl, setFocusUrl] = useState<string | null>(null);

  const collect = useCallback(() => {
    setOverview(collectCitations(messageRowOf(button.current), window.location.origin));
  }, []);
  // Markdown is lazy-loaded under Suspense. Observe only the answer body so a
  // later render updates the count without reacting to this drawer's own links.
  useLayoutEffect(() => {
    collect();
    const body = answerBodyOf(button.current);
    if (!body) return;
    const observer = new MutationObserver(collect);
    observer.observe(body, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["href"] });
    return () => observer.disconnect();
  }, [collect, contentKey]);

  useEffect(() => {
    const body = answerBodyOf(button.current);
    if (!body || typeof body.addEventListener !== "function") return;
    const onClick = (event: Event) => {
      const link = (event.target as Element | null)?.closest?.(".message-markdown a[href]");
      const url = link ? citationMarkerTarget(link, window.location.origin) : null;
      if (!url) return;
      event.preventDefault();
      setFocusUrl(url);
      openDrawerRef.current();
    };
    body.addEventListener("click", onClick);
    return () => body.removeEventListener("click", onClick);
  }, [contentKey]);
  // Runs once per opening, so a later answer update never takes keyboard focus back.
  useEffect(() => {
    if (!open || !focusUrl) return;
    const item = dialog.current?.querySelector<HTMLElement>(".answer-sources__item--focused");
    item?.scrollIntoView?.({ block: "nearest" });
    item?.querySelector?.("a")?.focus({ preventScroll: true });
  }, [open, focusUrl]);

  const openDrawer = () => { collect(); setOpen(true); if (!dialog.current?.open) dialog.current?.showModal(); };
  const openDrawerRef = useRef(openDrawer);
  openDrawerRef.current = openDrawer;
  return {
    anchor, dialog, overview, focusUrl,
    openAll: () => { setFocusUrl(null); openDrawer(); },
    onClosed: () => setOpen(false),
  };
}

// The one entry from an answer to its evidence: a
// visible button with the number of cited sources that opens a right-side
// drawer with a compact, openable source list.
export function AnswerSourcesButton({ contentKey, quietWhenNone = false }: {
  contentKey: string;
  /** An intermediate tool step shows the chip only when it cites sources. */
  quietWhenNone?: boolean;
}) {
  const id = useId();
  const { anchor, dialog, overview, focusUrl, openAll, onClosed } = useAnswerSources(contentKey);
  const count = overview.rows.length;

  if (quietWhenNone && !count) return <span ref={anchor} hidden data-testid="answer-sources-quiet" />;

  return <>
    <button ref={anchor} type="button"
      className={`answer-sources__button${count ? " answer-sources__button--has-sources" : ""}`}
      onClick={openAll} aria-haspopup="dialog">
      {count ? `Sources · ${count}` : "Sources · none cited"}
    </button>
    <AnswerSourcesDrawer dialog={dialog} titleId={`${id}-title`} overview={overview} focusUrl={focusUrl} onClosed={onClosed} />
  </>;
}
