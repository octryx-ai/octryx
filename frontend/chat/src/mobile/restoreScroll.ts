const RETRY_MS = 100;
const MAX_TRIES = 20;
const HANDS_ON = ["touchstart", "wheel", "keydown"] as const;

/** Scrolls to `top`, again while the list is still loading and too short; the person's own touch ends it. */
export function restoreScroll(top: number): () => void {
  let timer = 0;
  let tries = 0;
  const stop = () => {
    window.clearTimeout(timer);
    HANDS_ON.forEach((name) => window.removeEventListener(name, stop));
  };
  const step = () => {
    window.scrollTo?.(0, top);
    tries += 1;
    const reached = Math.abs((window.scrollY ?? top) - top) <= 1;
    if (reached || tries >= MAX_TRIES) stop();
    else timer = window.setTimeout(step, RETRY_MS);
  };
  if (top > 0) HANDS_ON.forEach((name) => window.addEventListener(name, stop, { passive: true }));
  step();
  return stop;
}
