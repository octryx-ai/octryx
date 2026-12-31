import type { Scene, SceneLine } from "./systemMapScene";
import type { Box } from "./viewportMath";

// World pixels. Dependencies run downwards: users above, what they use below. The card styles read the sizes from here.
export const CARD = 228;
export const CARD_HEAD = 52;
export const CARD_FOOT = 44;
const CARD_HEIGHT = CARD_HEAD + CARD_FOOT;
const GAP = 28;
const PAD = 16;
const LANE = 40; // Room for the curves beside a single column.
const ROW_GAP = 64;
const STACK_GAP = 20;
const REGION_HEAD = 44;
const MAX_COLUMNS = 4;
const FRAME = 54; // What the viewport keeps free around a world that fits.

export type Curve = { d: string; labelX: number; labelY: number };
export type SceneLayout = { width: number; height: number; region: Box | null; cards: Map<string, Box>; curves: Map<string, Curve> };

export const columnsFor = (width: number) => Math.min(MAX_COLUMNS, Math.max(1, Math.floor((width - FRAME) / (CARD + GAP))));

/** Longest dependency chain above each linked card; a cycle is entered where the least points in. */
function dependencyRanks(ids: string[], lines: SceneLine[]): Map<string, number> {
  const known = new Set(ids);
  const inner = lines.filter((line) => known.has(line.from) && known.has(line.to));
  const remaining = new Set(ids.filter((id) => inner.some((line) => line.from === id || line.to === id)));
  const ranks = new Map<string, number>();
  while (remaining.size) {
    const open = inner.filter((line) => remaining.has(line.from) && remaining.has(line.to));
    const pull = (id: string) => open.reduce((sum, line) => sum + (line.to === id ? line.count : 0) - (line.from === id ? line.count : 0), 0);
    const free = [...remaining].filter((id) => !open.some((line) => line.to === id));
    const next = (free.length ? free : [...remaining]).reduce((best, id) => (pull(id) < pull(best) ? id : best));
    const above = inner.flatMap((line) => (line.to === next ? ranks.get(line.from) ?? [] : []));
    ranks.set(next, Math.max(-1, ...above) + 1);
    remaining.delete(next);
  }
  return ranks;
}

function rowsOf(ids: string[], lines: SceneLine[], columns: number): string[][] {
  const ranks = dependencyRanks(ids, lines);
  const levels = new Map<number, string[]>();
  ids.forEach((id) => {
    const rank = ranks.get(id) ?? Number.MAX_SAFE_INTEGER;
    levels.set(rank, [...levels.get(rank) ?? [], id]);
  });
  return [...levels].sort(([left], [right]) => left - right).flatMap(([, level]) =>
    Array.from({ length: Math.ceil(level.length / columns) }, (_, index) => level.slice(index * columns, (index + 1) * columns)));
}

/** Both directions and both kinds of evidence between two cards keep their own line. */
const lineOffset = (line: SceneLine, down: boolean) => (down ? -12 : 12) + (line.verified ? -5 : 5);

function curveOf(line: SceneLine, from: Box, to: Box, single: boolean): Curve {
  const shift = lineOffset(line, to.y > from.y);
  if (single) {
    const x = from.x + CARD;
    const start = from.y + CARD_HEIGHT / 2 + shift;
    const end = to.y + CARD_HEIGHT / 2 + shift;
    const bend = Math.min(LANE + 8, 16 + Math.abs(end - start) / 10);
    return { d: `M ${x} ${start} C ${x + bend} ${start}, ${x + bend} ${end}, ${x} ${end}`, labelX: x + bend * 0.75, labelY: (start + end) / 2 };
  }
  const left = from.x + CARD / 2 + shift;
  const right = to.x + CARD / 2 + shift;
  if (from.y === to.y) {
    const y = from.y + CARD_HEIGHT;
    return { d: `M ${left} ${y} C ${left} ${y + 40}, ${right} ${y + 40}, ${right} ${y}`, labelX: (left + right) / 2, labelY: y + 30 };
  }
  const down = to.y > from.y;
  const start = down ? from.y + CARD_HEIGHT : from.y;
  const end = down ? to.y : to.y + CARD_HEIGHT;
  const middle = (start + end) / 2;
  // The label sits in the gap next to the source, because a long line continues behind other cards.
  const t = Math.min(0.5, 21 / Math.max(1, Math.abs(end - start)));
  return {
    d: `M ${left} ${start} C ${left} ${middle}, ${right} ${middle}, ${right} ${end}`,
    labelX: left + (right - left) * (3 * t ** 2 - 2 * t ** 3),
    labelY: start + (end - start) * (1.5 * t * (1 - t) + t ** 3),
  };
}

export function layoutScene(scene: Scene, columns: number): SceneLayout {
  const single = columns === 1;
  const gap = single ? STACK_GAP : ROW_GAP;
  const content = columns * (CARD + GAP) - GAP;
  const width = content + 2 * PAD + (single ? LANE : 0);
  const cards = new Map<string, Box>();
  let top = PAD;

  const middleOfLinked = (id: string) => {
    const xs = scene.lines.flatMap((line) => (line.from === id ? cards.get(line.to)?.x ?? [] : line.to === id ? cards.get(line.from)?.x ?? [] : []));
    return xs.length ? xs.reduce((sum, x) => sum + x, 0) / xs.length : Number.MAX_SAFE_INTEGER;
  };
  const put = (ids: string[]) => rowsOf(ids, scene.lines, columns).forEach((row) => {
    const ordered = row.map((id) => ({ id, middle: middleOfLinked(id) })).sort((left, right) => left.middle - right.middle);
    const start = PAD + (content - row.length * (CARD + GAP) + GAP) / 2;
    ordered.forEach(({ id }, index) => cards.set(id, { x: start + index * (CARD + GAP), y: top, width: CARD, height: CARD_HEIGHT }));
    top += CARD_HEIGHT + gap;
  });

  const inside = scene.cards.filter((card) => card.inside).map((card) => card.id);
  const outside = scene.cards.filter((card) => !card.inside).map((card) => card.id);
  const used = new Set(scene.lines.map((line) => line.to));
  put(outside.filter((id) => !used.has(id)));
  let region: Box | null = null;
  if (scene.scope.kind === "root") put(inside);
  else {
    const start = top;
    top += REGION_HEAD;
    put(inside);
    region = { x: 0, y: start, width, height: top - gap + PAD - start };
    top = start + region.height + gap;
  }
  put(outside.filter((id) => used.has(id)));

  const curves = new Map<string, Curve>();
  scene.lines.forEach((line) => {
    const from = cards.get(line.from);
    const to = cards.get(line.to);
    if (from && to) curves.set(line.id, curveOf(line, from, to, single));
  });
  return { width, height: Math.max(CARD_HEIGHT, top - gap + PAD), region, cards, curves };
}

/** What a new view shows first: the wanted card, else the start of the map at full width. */
export const openingBox = (layout: SceneLayout, wanted: string | null): Box =>
  ({ ...(layout.cards.get(wanted ?? "") ?? { x: 0, y: 0, width: layout.width, height: Math.min(layout.height, 320) }) });

const DIRECTIONS: Record<string, [number, number]> = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] };

/** The nearest card in the direction of an arrow key. */
export function nextCard({ cards }: SceneLayout, current: string, key: string): string | null {
  const from = cards.get(current);
  const direction = DIRECTIONS[key];
  if (!from || !direction) return null;
  const [dx, dy] = direction;
  let best: { id: string; cost: number } | null = null;
  for (const [id, box] of cards) {
    const x = box.x - from.x;
    const y = box.y - from.y;
    const ahead = x * dx + y * dy;
    const cost = ahead + 2 * Math.abs(x * dy + y * dx);
    if (ahead > 0 && (dy !== 0 || y === 0) && (!best || cost < best.cost)) best = { id, cost };
  }
  return best?.id ?? null;
}
