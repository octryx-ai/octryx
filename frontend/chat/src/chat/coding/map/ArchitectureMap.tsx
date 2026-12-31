import { useId, useMemo, type CSSProperties } from "react";

import { text, useLocale, type Locale } from "../../../i18n/index";
import type { WorkspaceImpact } from "./api";
import { HEAD, pathBox, ROW, type ArchitectureLayout, type Box, type LinkBundle, type PlacedModule } from "./architectureLayout";
import { buildArchitecture, type ArchitectureFile, type ArchitectureModel } from "./architectureModel";
import { ArchitectureViewport } from "./ArchitectureViewport";
import { shortRevision } from "./codeMapModel";
import { distanceWord, levelWord, relationWord } from "./codeMapWords";
import { selectedBox, useArchitectureView, useStackedFrame } from "./useArchitectureView";
import "./architectureMap.css";

type ArchitectureMapProps = {
  impact: WorkspaceImpact;
  repositoryName: (id: string) => string;
  onSelect: (nodeId: string) => void;
  current: string | null;
  changed?: ReadonlySet<string>;
};

const TITLE_LINKS = 8;

const place = (box: Box): CSSProperties => ({ left: box.x, top: box.y, width: box.width, height: box.height });
const classes = (...names: (string | false)[]) => names.filter(Boolean).join(" ");
const sizes = { "--architecture-head": `${HEAD}px`, "--architecture-row": `${ROW}px` } as CSSProperties;

const columnWord = (locale: Locale, distance: number | null) => {
  if (distance === null) return text(locale, "Linked tests", "Verknüpfte Tests");
  return distance === 0 ? text(locale, "Start of the change", "Start der Änderung") : distanceWord(locale, distance);
};

/** The name of a repository, with its id where two of them share a name. */
function groupNames(model: ArchitectureModel, repositoryName: (id: string) => string) {
  const names = new Map(model.groups.map(({ repository }) => [repository, repositoryName(repository)]));
  return (id: string) => {
    const name = names.get(id) ?? id;
    return [...names.values()].filter((item) => item === name).length > 1 ? `${name} (${id})` : name;
  };
}

export function ArchitectureMap({ impact, repositoryName, onSelect, current, changed }: ArchitectureMapProps) {
  const locale = useLocale();
  const model = useMemo(() => buildArchitecture(impact), [impact]);
  const { frame, stacked } = useStackedFrame();
  const view = useArchitectureView(model, impact, current, stacked);
  const { open, full, focus, path, layout, pathFiles } = view;
  if (!model.modules.length) return null;

  const allOpen = model.modules.every((module) => open.has(module.id));
  const groupName = groupNames(model, repositoryName);
  const choose = (id: string) => {
    if (id !== current) view.pick(id);
    onSelect(id);
  };

  return (
    <div ref={frame} className="architecture-map" style={sizes}>
      <MapBar allOpen={allOpen} onToggleAll={() => view.openOnly(allOpen ? [] : model.modules.map((module) => module.id))} />
      <ArchitectureViewport width={layout.width} height={layout.height} focus={focus} resetFocus={selectedBox(model, layout, current) ?? pathBox(model, layout, path)}>
        {layout.columns.map(({ distance, x, width }) => (
          <span key={String(distance)} className="architecture-map__column" style={{ left: x, width }}>{columnWord(locale, distance)}</span>
        ))}
        {layout.groups.map(({ group, box }) => (
          <div key={group.id} className="architecture-map__group" style={place(box)} data-testid="architecture-group">
            <strong title={groupName(group.repository)}>{groupName(group.repository)}</strong>
            <code title={group.revision}>{shortRevision(group.revision)}</code>
          </div>
        ))}
        <Links layout={layout} model={model} />
        {layout.modules.map((placed) => (
          <ModuleCard changed={changed} key={placed.module.id} placed={placed} current={current} pathFiles={pathFiles} onChoose={choose}
            full={full.has(placed.module.id)}
            onToggle={() => view.toggleOpen(placed.module.id)}
            onToggleFull={() => view.toggleFull(placed.module.id)} />
        ))}
      </ArchitectureViewport>
    </div>
  );
}

function MapBar({ allOpen, onToggleAll }: { allOpen: boolean; onToggleAll: () => void }) {
  const locale = useLocale();
  return (
    <div className="architecture-map__bar">
      <p className="architecture-map__legend">
        <span><i className="architecture-map__key" />{text(locale, "Verified in code", "Im Code belegt")}</span>
        <span><i className="architecture-map__key is-uncertain" />{text(locale, "Not fully verified", "Nicht vollständig belegt")}</span>
        <span><i className="architecture-map__key is-on-path" />{text(locale, "Chosen path", "Gewählter Pfad")}</span>
      </p>
      <button type="button" className="code-map__button" onClick={onToggleAll}>
        {allOpen ? text(locale, "Collapse all", "Alle einklappen") : text(locale, "Expand all", "Alle ausklappen")}
      </button>
    </div>
  );
}

function Links({ layout, model }: { layout: ArchitectureLayout; model: ArchitectureModel }) {
  const markerId = useId().replace(/[^\w-]/g, "");
  return (
    <svg className="architecture-map__links" width={layout.width} height={layout.height}>
      <defs>
        {["", "is-on-path"].map((state) => (
          <marker key={state} id={markerId + state} viewBox="0 0 8 8" refX="8" refY="4" markerWidth="8" markerHeight="8"
            markerUnits="userSpaceOnUse" orient="auto"><path d="M 0 0 L 8 4 L 0 8 z" className={classes("architecture-map__arrow", state)} /></marker>
        ))}
      </defs>
      {layout.bundles.map((bundle) => <Link key={bundle.id} bundle={bundle} model={model} markerId={markerId} />)}
    </svg>
  );
}

function Link({ bundle, model, markerId }: { bundle: LinkBundle; model: ArchitectureModel; markerId: string }) {
  const locale = useLocale();
  const { links, onPath, verified } = bundle;
  const fileName = (id: string) => model.files.get(id)?.name ?? id;
  const lines = links.slice(0, TITLE_LINKS).map((link) => {
    const object = link.source === link.from ? link.to : link.from;
    return `${fileName(link.source)} ${relationWord(locale, link.relation)} ${fileName(object)} · ${levelWord(locale, link.level)}`;
  });
  if (links.length > TITLE_LINKS) lines.push(`+${links.length - TITLE_LINKS}`);
  const title = lines.join("\n");
  return (
    <g role="img" aria-label={title} data-testid="architecture-link"
      className={classes("architecture-map__link", !verified && "is-uncertain", onPath && "is-on-path")}>
      <title>{title}</title>
      <path className="architecture-map__hit" d={bundle.d} />
      <path className="architecture-map__line" d={bundle.d} markerEnd={`url(#${markerId}${onPath ? "is-on-path" : ""})`} />
      {links.length > 1 ? <text x={bundle.labelX} y={bundle.labelY}>{links.length}</text> : null}
    </g>
  );
}

function ModuleCard({ changed, placed, current, pathFiles, full, onChoose, onToggle, onToggleFull }: {
  changed?: ReadonlySet<string>; placed: PlacedModule; current: string | null; pathFiles: Set<string | undefined>; full: boolean;
  onChoose: (id: string) => void; onToggle: () => void; onToggleFull: () => void;
}) {
  const locale = useLocale();
  const { module, box, open, rows, hidden } = placed;
  const count = module.files.length;
  const name = module.directory.split("/").pop() || text(locale, "Repository root", "Hauptverzeichnis");
  return (
    <div style={place(box)} data-testid="architecture-module"
      className={classes("architecture-map__module", module.distance === 0 && "is-start",
        module.files.some((file) => pathFiles.has(file.id)) && "is-on-path")}>
      <button type="button" className="architecture-map__head" aria-expanded={open} title={module.directory || "/"} onClick={onToggle}>
        <strong>{name}</strong>
        <span>{count === 1 ? text(locale, "1 file", "1 Datei") : text(locale, `${count} files`, `${count} Dateien`)}</span>
        <code>{module.directory || "/"}</code>
      </button>
      {rows.map((file) => (
        <FileRow inDiff={changed?.has(file.id)} key={file.id} file={file} onPath={pathFiles.has(file.id)} onChoose={onChoose}
          selected={current !== null && file.nodeIds.includes(current)} />
      ))}
      {open && (hidden || full) ? (
        <button type="button" className="architecture-map__file architecture-map__rest" onClick={onToggleFull}>
          {full ? text(locale, "Show fewer", "Weniger anzeigen") : text(locale, `Show ${hidden} more`, `${hidden} weitere anzeigen`)}
        </button>
      ) : null}
    </div>
  );
}

function fileWord(locale: Locale, file: ArchitectureFile): string {
  const words = file.test ? [text(locale, "Test", "Test")] : [];
  if (file.distance === 0) words.unshift(text(locale, "Start", "Start"));
  else if (file.distance === 1) words.unshift(text(locale, "Direct", "Direkt"));
  else if (file.distance) words.unshift(text(locale, `${file.distance} steps`, `${file.distance} Schritte`));
  return words.join(" · ");
}

function FileRow({ inDiff, file, onPath, selected, onChoose }: {
  inDiff?: boolean; file: ArchitectureFile; onPath: boolean; selected: boolean; onChoose: (id: string) => void;
}) {
  const locale = useLocale();
  const { target, level } = file;
  const shared = {
    title: file.path, "data-testid": "architecture-file",
  };
  const fileClass = classes(onPath && "is-on-path", selected && "is-selected");
  const content = (
    <>
      <i className={classes("architecture-map__dot", file.distance === 0 && "is-start", level === "verified" && "is-verified")} />
      <span className="architecture-map__name">{file.name}</span>
      <span className="architecture-map__tag">{inDiff ? text(locale, "In diff", "Im Diff") : fileWord(locale, file)}</span>
      {level ? <span className="ds-visually-hidden">{levelWord(locale, level)}</span> : null}
    </>
  );
  return target
    ? <button className={`architecture-map__file ${fileClass}`} {...shared} type="button" aria-pressed={selected} onClick={() => onChoose(target)}>{content}</button>
    : <div className={`architecture-map__file ${fileClass}`} {...shared}>{content}</div>;
}
