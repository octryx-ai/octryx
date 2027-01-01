// The chart as a list, for the keyboard and for screen readers: every box in the order the run reaches it, with where
// each of its results leads; and what is selected, in words.
import { say } from "./canvasText";
import type { PhasedGraph } from "./phasedGraphTypes";

/** What is selected, in words; an arrow is named by the boxes it joins. */
export function selectionWords(graph: PhasedGraph, selectedIds: ReadonlySet<string>, edgeId: string | null): string {
  const title = (id: string) => graph.boxes.find((box) => box.id === id)?.title ?? "";
  if (selectedIds.size > 1) return say(`${selectedIds.size} boxes selected`, `${selectedIds.size} Boxen gewählt`);
  const [only] = selectedIds;
  if (only) return say(`Selected: ${title(only)}`, `Gewählt: ${title(only)}`);
  const arrow = edgeId ? graph.arrows.find((item) => item.edgeIds.includes(edgeId)) : undefined;
  if (arrow) {
    const route = `${title(arrow.source)} → ${title(arrow.target)}`;
    return say(`Selected arrow: ${route}`, `Gewählter Pfeil: ${route}`);
  }
  return say("Nothing selected. Choose a box to see its settings.", "Nichts gewählt. Wählen Sie eine Box, um ihre Einstellungen zu sehen.");
}

export type ListWay = { key: string; label: string; target: string; back: boolean };
export type ListStep = { id: string; title: string; kindLabel: string; ways: ListWay[] };

export function listSteps(graph: PhasedGraph): ListStep[] {
  const byId = new Map(graph.boxes.map((box) => [box.id, box]));
  const forward = graph.arrows.filter((arrow) => !arrow.loop);
  const order: string[] = [];
  const seen = new Set<string>();
  const visit = (first: string) => {
    const queue = [first];
    while (queue.length) {
      const id = queue.shift()!;
      if (seen.has(id) || !byId.has(id)) continue;
      seen.add(id);
      order.push(id);
      queue.push(...forward.filter((arrow) => arrow.source === id).map((arrow) => arrow.target));
    }
  };
  graph.boxes.filter((box) => box.family === "start").forEach((box) => visit(box.id));
  // A box nothing leads to yet (just added) still belongs in the list.
  graph.boxes.forEach((box) => visit(box.id));
  return order.map((id) => {
    const box = byId.get(id)!;
    return {
      id, title: box.title, kindLabel: box.kindLabel,
      ways: graph.arrows.filter((arrow) => arrow.source === id && byId.has(arrow.target)).map((arrow) => ({
        key: arrow.id, label: arrow.label, target: byId.get(arrow.target)!.title, back: arrow.loop,
      })),
    };
  });
}
