import type { ImpactPath } from "./api";
import type { ArchitectureFile, ArchitectureGroup, ArchitectureLink, ArchitectureModel, ArchitectureModule } from "./architectureModel";

// World pixels. The card styles read the header and row height from here.
export const HEAD = 60;
export const ROW = 44;
export const ROW_LIMIT = 6;
const CARD = 280;
const GAP = 112;
const STACK = 16;
const COLUMN_HEAD = 32;
const GROUP_HEAD = 48;
const PAD = 20;
const LOOP = 56; // Room at the right for links inside the last column.

export type Box = { x: number; y: number; width: number; height: number };

export type PlacedModule = { module: ArchitectureModule; box: Box; open: boolean; rows: ArchitectureFile[]; hidden: number };

/** All links between the same two visible ends, drawn as one line. */
export type LinkBundle = {
  id: string; from: string; to: string; links: ArchitectureLink[]; verified: boolean; onPath: boolean;
  d: string; labelX: number; labelY: number;
};

export type ArchitectureLayout = {
  width: number;
  height: number;
  columns: { distance: number | null; x: number; width: number }[];
  groups: { group: ArchitectureGroup; box: Box }[];
  modules: PlacedModule[];
  bundles: LinkBundle[];
};

type LayoutOptions = { stacked?: boolean; open: ReadonlySet<string>; full: ReadonlySet<string>; path: ImpactPath | null };
type Anchor = { id: string; column: number; left: number; right: number; y: number };

/** Modules by group and column; inside a column they follow the modules that lead to them, which avoids crossings. */
function orderModules(model: ArchitectureModel): ArchitectureModule[] {
  const before = new Map<string, Set<string>>();
  model.links.forEach((link) => {
    const from = model.files.get(link.from)?.module;
    const to = model.files.get(link.to)?.module;
    if (from && to && from !== to) before.set(to, (before.get(to) ?? new Set<string>()).add(from));
  });
  const groupIndex = new Map(model.groups.map((group, index) => [group.id, index]));
  const rank = new Map<string, number>();
  return model.columns.flatMap((distance) => {
    const members = model.modules.filter((module) => module.distance === distance).map((module) => {
      const known = [...before.get(module.id) ?? []].flatMap((id) => rank.get(id) ?? []);
      const position = known.length ? known.reduce((sum, value) => sum + value, 0) / known.length : Number.MAX_SAFE_INTEGER;
      return { module, position, group: groupIndex.get(module.group) ?? 0 };
    });
    members.sort((left, right) => left.group - right.group || left.position - right.position
      || left.module.directory.localeCompare(right.module.directory));
    members.forEach(({ module }, index) => rank.set(module.id, index));
    return members.map(({ module }) => module);
  });
}

function curve(from: Anchor, to: Anchor) {
  const forward = to.column > from.column;
  const back = to.column < from.column;
  const start = back ? from.left : from.right;
  const end = forward ? to.left : to.right;
  const bend = forward ? (end - start) / 2 : GAP / 2;
  const first = back ? start - bend : start + bend;
  const second = forward ? end - bend : end + bend;
  return {
    d: `M ${start} ${from.y} C ${first} ${from.y}, ${second} ${to.y}, ${end} ${to.y}`,
    labelX: (start + 3 * first + 3 * second + end) / 8,
    labelY: (from.y + to.y) / 2,
  };
}

export function layoutArchitecture(model: ArchitectureModel, { open, full, path, stacked = false }: LayoutOptions): ArchitectureLayout {
  const pathFiles = new Set(path?.node_ids.map((id) => model.fileOf.get(id)));
  const pathEdges = new Set(path?.edge_ids);
  const columns = (stacked ? [0] : model.columns).map((distance, index) => ({ distance, x: PAD + index * (CARD + GAP), width: CARD }));
  const width = PAD + columns.length * (CARD + GAP) - GAP + LOOP;
  const ordered = orderModules(model);
  const modules: PlacedModule[] = [];
  const anchors = new Map<string, Anchor>();
  let top = stacked ? 0 : COLUMN_HEAD;

  const groups = model.groups.map((group) => {
    const bottoms = columns.map(() => top + GROUP_HEAD);
    ordered.filter((module) => module.group === group.id).forEach((module) => {
      const column = stacked ? 0 : model.columns.indexOf(module.distance);
      const isOpen = open.has(module.id);
      const rows = !isOpen ? [] : full.has(module.id) ? module.files
        : module.files.filter((file, index) => index < ROW_LIMIT || pathFiles.has(file.id));
      const toggles = isOpen && module.files.length > ROW_LIMIT ? 1 : 0;
      const box = { x: columns[column].x, y: bottoms[column], width: CARD, height: HEAD + (rows.length + toggles) * ROW };
      bottoms[column] += box.height + STACK;
      modules.push({ module, box, open: isOpen, rows, hidden: module.files.length - rows.length });
      module.files.forEach((file) => {
        // A file without a visible row is represented by the header of its module.
        const row = rows.indexOf(file);
        anchors.set(file.id, { id: row < 0 ? module.id : file.id, column, left: box.x, right: box.x + CARD,
          y: box.y + (row < 0 ? HEAD / 2 : HEAD + (row + 0.5) * ROW) });
      });
    });
    const box = { x: 0, y: top, width, height: Math.max(...bottoms) - STACK + PAD - top };
    top += box.height + STACK;
    return { group, box };
  });

  const bundles = new Map<string, LinkBundle>();
  model.links.forEach((link) => {
    const from = anchors.get(link.from);
    const to = anchors.get(link.to);
    if (!from || !to || from.id === to.id) return;
    const id = JSON.stringify([from.id, to.id]);
    const bundle: LinkBundle = bundles.get(id) ?? { id, from: from.id, to: to.id, links: [], verified: true, onPath: false, ...curve(from, to) };
    bundle.links.push(link);
    bundle.verified &&= link.level === "verified";
    bundle.onPath ||= pathEdges.has(link.id);
    bundles.set(id, bundle);
  });

  return {
    width, height: Math.max(top - STACK, COLUMN_HEAD), columns: stacked ? [] : columns, groups, modules,
    // The chosen path is painted last, above the others.
    bundles: [...bundles.values()].sort((left, right) => Number(left.onPath) - Number(right.onPath)),
  };
}

/** The area around every module on the path, from the start of the change to the chosen item. */
export function pathBox(model: ArchitectureModel, layout: ArchitectureLayout, path: ImpactPath | null): Box | null {
  const wanted = new Set(path?.node_ids.map((id) => model.files.get(model.fileOf.get(id) ?? "")?.module));
  const boxes = layout.modules.filter(({ module }) => wanted.has(module.id)).map(({ box }) => box);
  if (!boxes.length) return null;
  const x = Math.min(...boxes.map((box) => box.x));
  const y = Math.min(...boxes.map((box) => box.y));
  return { x, y, width: Math.max(...boxes.map((box) => box.x + box.width)) - x,
    height: Math.max(...boxes.map((box) => box.y + box.height)) - y };
}
