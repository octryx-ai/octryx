// Folding is a view only: it never moves a box, so a hand-made layout stays as it is.
import { orWord, say } from "./canvasText";
import { BOX_HEIGHT, BOX_WIDTH, GROUP_HEAD, GROUP_PAD, type BoxBadge, type GraphArrow, type GraphBox, type GraphGroup, type GroupKind, type PhasedGraph, type Point } from "./phasedGraphTypes";

export const groupCount = (count: number, kind: GroupKind | undefined): string => (kind === "steps"
  ? say(`${count} steps`, `${count} Schritte`) : say(`${count} boxes`, `${count} Boxen`));

export type Frame = { x: number; y: number; width: number; height: number };

export function groupFrame(members: string[], positions: Map<string, Point>, heights: Map<string, number>): Frame | null {
  const placed = members.filter((id) => positions.has(id));
  if (!placed.length) return null;
  const left = Math.min(...placed.map((id) => positions.get(id)!.x));
  const top = Math.min(...placed.map((id) => positions.get(id)!.y));
  const right = Math.max(...placed.map((id) => positions.get(id)!.x + BOX_WIDTH));
  const bottom = Math.max(...placed.map((id) => positions.get(id)!.y + (heights.get(id) ?? BOX_HEIGHT)));
  return { x: left - GROUP_PAD, y: top - GROUP_HEAD, width: right - left + 2 * GROUP_PAD, height: bottom - top + GROUP_HEAD + GROUP_PAD };
}

export function foldedBox(group: GraphGroup, graph: PhasedGraph): GraphBox {
  const members = group.members.map((id) => graph.boxes.find((box) => box.id === id)!);
  const badges: BoxBadge[] = [];
  const repeated = say("↻ repeats", "↻ wiederholt sich");
  for (const badge of members.flatMap((box) => box.badges)) {
    const inside = group.members.includes(badge.target);
    const label = inside && badge.tone === "loop" ? `${repeated}${/ \(max \d+\)$/.exec(badge.label)?.[0] ?? ""}` : badge.label;
    if (!badges.some((item) => item.label === label)) badges.push({ ...badge, label });
  }
  // A loop inside the group disappears with the fold; the folded box says it repeats instead.
  for (const arrow of graph.arrows) {
    if (!arrow.loop || arrow.badge || !group.members.includes(arrow.source) || !group.members.includes(arrow.target)) continue;
    const label = `${repeated}${arrow.maxIterations ? ` (max ${arrow.maxIterations})` : ""}`;
    if (badges.some((item) => item.label === label)) continue;
    badges.unshift({ tone: "loop", label, target: arrow.target, title: arrow.title || label, edgeIds: [...arrow.edgeIds],
      when: arrow.when });
  }
  const count = groupCount(members.length, group.kind);
  return {
    id: group.id,
    kind: "group",
    family: group.family,
    kindLabel: say("Group", "Gruppe"),
    kindLine: `${say("Group", "Gruppe")} · ${count}`,
    title: group.title,
    subtitle: (group.kind === "phase" || !group.kind ? members.slice(1) : members).map((box) => box.title).join(" · "),
    errorPath: false,
    goodEnd: false,
    offPath: false,
    aside: false,
    badges,
  };
}

export function foldGraph(graph: PhasedGraph, folded: ReadonlySet<string>): PhasedGraph {
  const closed = graph.groups.filter((group) => folded.has(group.id));
  if (!closed.length) return graph;
  const owner = new Map<string, GraphGroup>();
  for (const group of closed) group.members.forEach((id) => owner.set(id, group));
  const boxes: GraphBox[] = [];
  for (const box of graph.boxes) {
    const group = owner.get(box.id);
    if (!group) boxes.push(box);
    else if (group.members[0] === box.id) boxes.push(foldedBox(group, graph));
  }
  return {
    boxes,
    arrows: foldArrows(graph.arrows, closed, folded),
    groups: graph.groups.filter((group) => !folded.has(group.id)),
  };
}

export function foldArrows(arrows: GraphArrow[], groups: GraphGroup[], folded: ReadonlySet<string>): GraphArrow[] {
  const owner = new Map<string, string>();
  for (const group of groups) if (folded.has(group.id)) group.members.forEach((id) => owner.set(id, group.id));
  if (!owner.size) return arrows;
  const result: GraphArrow[] = [];
  const seen = new Map<string, GraphArrow>();
  for (const arrow of arrows) {
    const source = owner.get(arrow.source) ?? arrow.source;
    const target = owner.get(arrow.target) ?? arrow.target;
    if (source === target) continue;
    const key = `${source}->${target}`;
    const existing = seen.get(key);
    if (existing) {
      if (arrow.label && !existing.label.split(orWord()).includes(arrow.label)) {
        existing.label = existing.label ? `${existing.label}${orWord()}${arrow.label}` : arrow.label;
      }
      if (existing.tone !== arrow.tone) existing.tone = "neutral";
      continue;
    }
    const next = { ...arrow, source, target, edgeIds: [...arrow.edgeIds] };
    seen.set(key, next);
    result.push(next);
  }
  return result;
}
