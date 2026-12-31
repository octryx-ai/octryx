import { fileKey, lineage, type Place, type SystemLink, type SystemModel } from "./systemMapModel";

// Bounds of one view. Everything beyond them stays reachable by page, search or the list of connections.
export const PAGE_SIZE = 16;
export const OUTSIDE_LIMIT = 6;
export const LINE_LIMIT = 60;
export const REST = "rest";
export const ELSEWHERE = "elsewhere";

/** "rest" stands for the other pages of the open place, "elsewhere" for outside places without their own card. */
export type SceneCard = { folded?: Place[]; id: string; place: Place | null; inside: boolean; count: number };

/** All dependencies in one direction between two cards, with the same evidence. */
export type SceneLine = {
  id: string; from: string; to: string; verified: boolean; count: number; crossing: number; links: SystemLink[];
};

export type Scene = { scope: Place; page: number; pages: number; cards: SceneCard[]; lines: SceneLine[] };

export const pageOf = (scope: Place, child: Place) => Math.max(0, Math.floor(scope.children.indexOf(child) / PAGE_SIZE));

export function buildScene(model: SystemModel, scope: Place, wantedPage: number): Scene {
  const pages = Math.max(1, Math.ceil(scope.children.length / PAGE_SIZE));
  const page = Math.min(wantedPage, pages - 1);
  const shown = scope.children.slice(page * PAGE_SIZE, (page + 1) * PAGE_SIZE);
  const around = new Set(lineage(scope));
  const standIns = new Map<string, Place>();

  // The child of the scope that holds the file or, for a file outside, the largest place that does not hold the scope.
  const standIn = (fileId: string): Place | null => {
    let place = standIns.get(fileId) ?? model.places.get(fileKey(fileId));
    if (!place) return null;
    while (place.parent && !around.has(place.parent)) place = place.parent;
    standIns.set(fileId, place);
    return place;
  };

  const weights = new Map<Place, number>();
  const pairs = model.links.flatMap((link) => {
    const from = standIn(link.source);
    const to = standIn(link.target);
    if (!from || !to || from === to || (from.parent !== scope && to.parent !== scope)) return [];
    [from, to].forEach((place) => {
      if (place.parent !== scope) weights.set(place, (weights.get(place) ?? 0) + link.count);
    });
    return [{ link, from, to }];
  });

  const foreign = (place: Place) => Number(place.repository !== scope.repository);
  const outside = [...weights].sort(([left, leftWeight], [right, rightWeight]) => foreign(right) - foreign(left)
    || rightWeight - leftWeight || left.search.localeCompare(right.search)).map(([place]) => place);
  const cards: SceneCard[] = shown.map((place) => ({ id: place.id, place, inside: true, count: place.files }));
  if (pages > 1) cards.push({ id: REST, place: null, inside: true, count: scope.children.length - shown.length });
  outside.slice(0, OUTSIDE_LIMIT).forEach((place) => cards.push({ id: place.id, place, inside: false, count: place.files }));
  if (outside.length > OUTSIDE_LIMIT) cards.push({ id: ELSEWHERE, folded: outside.slice(OUTSIDE_LIMIT), place: null, inside: false, count: outside.length - OUTSIDE_LIMIT });

  const own = new Set(cards.map((card) => card.id));
  const cardOf = (place: Place) => (own.has(place.id) ? place.id : place.parent === scope ? REST : ELSEWHERE);
  const lines = new Map<string, SceneLine>();
  pairs.forEach(({ link, from: source, to: target }) => {
    const from = cardOf(source);
    const to = cardOf(target);
    if (from === to) return;
    const id = JSON.stringify([from, to, link.verified]);
    const line = lines.get(id) ?? { id, from, to, verified: link.verified, count: 0, crossing: 0, links: [] };
    line.count += link.count;
    if (source.repository !== target.repository) line.crossing += link.count;
    line.links.push(link);
    lines.set(id, line);
  });
  return { scope, page, pages, cards, lines: [...lines.values()].sort((left, right) => right.crossing - left.crossing
    || right.count - left.count || left.id.localeCompare(right.id)) };
}

export const touches = (line: SceneLine, picked: string | null) => line.id === picked || line.from === picked || line.to === picked;

/** The lines to draw: those of the picked card first, then the strongest. */
export function drawnLines(lines: SceneLine[], picked: string | null): SceneLine[] {
  if (lines.length <= LINE_LIMIT) return lines;
  return [...lines.filter((line) => touches(line, picked)), ...lines.filter((line) => !touches(line, picked))].slice(0, LINE_LIMIT);
}
