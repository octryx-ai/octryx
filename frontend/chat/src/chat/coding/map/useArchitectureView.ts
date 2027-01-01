// What the architecture map shows: which modules are open, which are listed in full, and what the viewport looks at.
import { useLayoutEffect, useMemo, useRef, useState } from "react";

import type { WorkspaceImpact } from "./api";
import { HEAD, layoutArchitecture, ROW, type Box } from "./architectureLayout";
import type { ArchitectureModel } from "./architectureModel";

type View = {
  stacked: boolean; impact: WorkspaceImpact; current: string | null; picked: string | null;
  open: ReadonlySet<string>; full: ReadonlySet<string>; focus: Box | null;
};

const OPEN_FILES = 20; // A map up to this size starts with every module open.

function toggled(set: ReadonlySet<string>, id: string): ReadonlySet<string> {
  const next = new Set(set);
  if (!next.delete(id)) next.add(id);
  return next;
}

/** The view after a new result or choice. A choice made on the map itself does not move the viewport. */
function enter(model: ArchitectureModel, impact: WorkspaceImpact, current: string | null, stacked: boolean, before?: View): View {
  const previous = before?.impact === impact ? before : undefined;
  const path = current ? model.paths.get(current) ?? null : null;
  const small = model.files.size <= OPEN_FILES;
  const open = new Set(previous?.open ?? model.modules.filter((module) => small || module.distance === 0).map((module) => module.id));
  const own = model.files.get(model.fileOf.get(current ?? "") ?? "");
  if (own) open.add(own.module);
  const full = previous?.full ?? new Set<string>();
  const focus = previous && previous.picked === current ? previous.focus
    : selectedBox(model, layoutArchitecture(model, { open, full, path, stacked }), current);
  return { impact, current, stacked, picked: null, open, full, focus };
}

export function selectedBox(model: ArchitectureModel, layout: ReturnType<typeof layoutArchitecture>, current: string | null) {
  const file = current ? model.files.get(model.fileOf.get(current) ?? "") : null;
  const card = file && layout.modules.find((entry) => entry.module.id === file.module);
  if (!file || !card) return null;
  const row = card.rows.indexOf(file);
  return row < 0 ? { ...card.box, height: HEAD }
    : { ...card.box, y: card.box.y + HEAD + row * ROW, height: ROW };
}

/** The frame to measure, and whether it is too narrow for columns side by side. */
export function useStackedFrame() {
  const frame = useRef<HTMLDivElement>(null);
  const [stacked, setStacked] = useState(false);
  useLayoutEffect(() => {
    const container = frame.current;
    if (!container || typeof ResizeObserver === "undefined") return;
    const measure = () => setStacked(container.clientWidth < 640);
    const observer = new ResizeObserver(measure);
    measure();
    observer.observe(container);
    return () => observer.disconnect();
  }, []);
  return { frame, stacked };
}

export function useArchitectureView(model: ArchitectureModel, impact: WorkspaceImpact, current: string | null, stacked: boolean) {
  const [stored, setStored] = useState(() => enter(model, impact, current, stacked));
  let view = stored;
  if (stored.impact !== impact || stored.current !== current || stored.stacked !== stacked) {
    view = enter(model, impact, current, stacked, stored);
    setStored(view);
  }
  const { open, full, focus } = view;
  const path = current ? model.paths.get(current) ?? null : null;
  const layout = useMemo(() => layoutArchitecture(model, { open, full, path, stacked }), [model, open, full, path, stacked]);
  const pathFiles = useMemo(() => new Set(path?.node_ids.map((id) => model.fileOf.get(id))), [model, path]);
  return {
    open, full, focus, path, layout, pathFiles,
    /** Remembers a choice made on the map, so that it does not move the viewport. */
    pick: (id: string) => setStored((value) => ({ ...value, picked: id })),
    openOnly: (ids: string[]) => setStored((value) => ({ ...value, open: new Set(ids) })),
    toggleOpen: (id: string) => setStored((value) => ({ ...value, open: toggled(value.open, id) })),
    toggleFull: (id: string) => setStored((value) => ({ ...value, full: toggled(value.full, id) })),
  };
}
