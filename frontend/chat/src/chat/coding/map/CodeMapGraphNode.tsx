// One placed node of the code map graph: a button when a path leads to it, plain content for the start of the change.
import type { CSSProperties } from "react";

import { text, useLocale } from "../../../i18n/index";
import type { ImpactNode, ImpactPath } from "./api";
import { graphLabel, shortPlace } from "./codeMapGraphLabels";
import type { GraphNode } from "./codeMapLayout";
import { pathLevel, placeLabel } from "./codeMapModel";
import { levelWord, typeWord } from "./codeMapWords";

const position = (place: GraphNode) => ({
  "--x": `${place.left}%`, "--y": `${place.top}px`,
  "--compact-x": `${place.compactLeft}px`, "--compact-y": `${place.compactTop}px`,
}) as CSSProperties;

function NodeContent({ node, repository }: { node: ImpactNode; repository: string }) {
  const locale = useLocale();
  return (
    <>
      <strong>{graphLabel(node)}</strong>
      <code>{shortPlace(node)}</code>
      <span className="code-map__muted">{repository} · {typeWord(locale, node.node_type)}</span>
    </>
  );
}

export function CodeMapGraphNode({ place, node, item, path, originRepository, repository, linkCount, onSelect, register }: {
  place: GraphNode;
  node: ImpactNode;
  /** The path that leads to this node; none for the start of the change. */
  item: ImpactPath | undefined;
  /** The chosen path. */
  path: ImpactPath;
  originRepository: string;
  repository: string;
  linkCount: number | undefined;
  onSelect: (id: string) => void;
  register: (id: string, element: HTMLButtonElement | null) => void;
}) {
  const locale = useLocale();
  const selected = place.id === path.node_id;
  const className = [item ? "" : "is-origin", selected ? "is-selected" : "",
    path.node_ids.includes(place.id) ? "is-on-chain" : "",
    node.repository === originRepository ? "" : "is-other-repository"].filter(Boolean).join(" ");
  const shared = { style: position(place), title: placeLabel(node.path, node.line_start) };
  const content = <>
    <NodeContent node={node} repository={repository} />
    {linkCount ? <span className="code-map__link-count" aria-label={text(locale, `Additional links: ${linkCount}`,
      `Weitere Verbindungen: ${linkCount}`)}>+{linkCount}</span> : null}
  </>;
  return item ? (
    <button className={`code-map__graph-node ${className}`} {...shared} type="button" data-testid="code-map-node" aria-pressed={selected}
      tabIndex={selected ? 0 : -1} onClick={() => onSelect(place.id)}
      ref={(element) => register(place.id, element)}>
      {content}
      <span className="ds-visually-hidden">{levelWord(locale, pathLevel(item))}</span>
    </button>
  ) : <div className={`code-map__graph-node ${className}`} {...shared}>{content}</div>;
}
