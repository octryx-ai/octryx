// The drawing of one map view: the region, the lines between the cards, the cards and the legend.
import { useId, type CSSProperties, type KeyboardEvent } from "react";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import { PlaceName } from "./RepositoryName";
import { ImpactMarks } from "./SystemMapMarkers";
import { cardMarks, type ImpactView, type MarkKind, type Marks } from "./systemMapImpact";
import { nextCard, type SceneLayout } from "./systemMapLayout";
import { lineage, type Place } from "./systemMapModel";
import { drawnLines, REST, touches, type Scene, type SceneCard, type SceneLine } from "./systemMapScene";
import { cardDetail, cardName, crossingWord, dependenciesWord, evidenceWord, filesWord, revisionWord, usesWord } from "./systemMapWords";
import type { Box } from "./viewportMath";

const LABEL_LIMIT = 24;
const place = (box: Box): CSSProperties => ({ left: box.x, top: box.y, width: box.width, height: box.height });
const classes = (...names: (string | false)[]) => names.filter(Boolean).join(" ");

export function Legend() {
  const locale = useLocale();
  return (
    <p className="system-map__legend">
      <span>{text(locale, "An arrow points to what is used", "Ein Pfeil zeigt auf das, was genutzt wird")}</span>
      <span><i className="system-map__key" />{evidenceWord(locale, true)}</span>
      <span><i className="system-map__key is-uncertain" />{evidenceWord(locale, false)}</span>
    </p>
  );
}

export function SceneView({ scene, layout, picked, impact, kind, onPick, onOpen, onTurn }: {
  scene: Scene; layout: SceneLayout; picked: string | null; impact: ImpactView | null; kind: MarkKind | null;
  onPick: (id: string) => void; onOpen: (place: Place) => void; onTurn: (page: number) => void;
}) {
  const locale = useLocale();
  const around = lineage(scene.scope).at(-2);
  const lines = drawnLines(scene.lines, picked);
  const active = lines.some((line) => touches(line, picked));
  const linked = new Set(lines.filter((line) => touches(line, picked)).flatMap((line) => [line.from, line.to]));

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return;
    const index = (event.target as Element).closest("[data-card]")?.getAttribute("data-card");
    const next = index ? nextCard(layout, scene.cards[Number(index)].id, event.key) : null;
    if (!next) return;
    event.preventDefault();
    const nextIndex = scene.cards.findIndex((card) => card.id === next);
    event.currentTarget.querySelector<HTMLElement>(`[data-card="${nextIndex}"] button`)?.focus();
  }

  return (
    <div onKeyDown={onKeyDown}>
      {layout.region ? (
        <div className="system-map__region" style={place(layout.region)}>
          <strong title={scene.scope.path}>{around ? <PlaceName place={around} /> : null}</strong>
          <code title={scene.scope.revision ?? undefined}>{revisionWord(locale, scene.scope.revision)}</code>
        </div>
      ) : null}
      <SceneLines lines={lines} layout={layout} picked={picked} active={active} onPick={onPick} />
      {scene.cards.map((card, index) => {
        const box = layout.cards.get(card.id);
        const marks = cardMarks(impact, scene, card);
        return box ? <Card key={card.id} card={card} index={index} box={box} marks={marks} hit={Boolean(kind && marks?.[kind])} picked={card.id === picked} faded={active && !linked.has(card.id)}
          onPick={onPick} onOpen={onOpen} onRest={() => onTurn((scene.page + 1) % scene.pages)} /> : null;
      })}
    </div>
  );
}

/** Hidden from assistive technology: the list of connections offers the same choices to the keyboard and to screen readers. */
function SceneLines({ lines, layout, picked, active, onPick }: {
  lines: SceneLine[]; layout: SceneLayout; picked: string | null; active: boolean; onPick: (id: string) => void;
}) {
  const locale = useLocale();
  const markerId = useId().replace(/[^\w-]/g, "");
  return (
    <svg className="system-map__lines" width={layout.width} height={layout.height} aria-hidden="true">
      <defs>
        {["is-verified", "is-uncertain", "is-picked"].map((state) => (
          <marker key={state} id={markerId + state} viewBox="0 0 8 8" refX="8" refY="4" markerWidth="10" markerHeight="10"
            markerUnits="userSpaceOnUse" orient="auto"><path d="M 0 0 L 8 4 L 0 8 z" className={`system-map__arrow ${state}`} /></marker>
        ))}
      </defs>
      {lines.map((line) => {
        const curve = layout.curves.get(line.id);
        if (!curve) return null;
        const on = touches(line, picked);
        const evidence = line.verified ? "is-verified" : "is-uncertain";
        return (
          <g key={line.id} data-testid="system-line" onClick={() => onPick(line.id)}
            className={classes("system-map__line", evidence, on && "is-picked", active && !on && "is-faded")}>
            <title>{`${evidenceWord(locale, line.verified)} · ${dependenciesWord(locale, line.count)}`}</title>
            <path className="system-map__hit" d={curve.d} />
            <path className="system-map__stroke" d={curve.d} markerEnd={`url(#${markerId}${on ? "is-picked" : evidence})`}
              strokeWidth={Math.min(4, 1.5 + Math.log10(Math.max(1, line.count)))} />
            {line.count > 1 && (on || lines.length <= LABEL_LIMIT)
              ? <text x={curve.labelX} y={curve.labelY}>{formatLocaleNumber(locale, line.count)}</text> : null}
          </g>
        );
      })}
    </svg>
  );
}

function Card({ card, index, box, marks, hit, picked, faded, onPick, onOpen, onRest }: {
  card: SceneCard; index: number; box: Box; marks?: Marks; hit: boolean; picked: boolean; faded: boolean;
  onPick: (id: string) => void; onOpen: (place: Place) => void; onRest: () => void;
}) {
  const locale = useLocale();
  const { place: item } = card;
  const name = cardName(locale, card);
  const opens = Boolean(item?.children.length) || card.id === REST;
  const main = () => {
    if (card.id === REST) onRest();
    else if (item && opens) onOpen(item);
    else onPick(card.id);
  };
  const connections = (
    <>
      <span>{item ? usesWord(locale, item) : text(locale, "Connections", "Verbindungen")}</span>
      {item && item.kind !== "repository" && item.crossing ? (
        <span className="system-map__crossing" title={crossingWord(locale, item.crossing)}>
          <span aria-hidden="true">⇄ {formatLocaleNumber(locale, item.crossing)}</span>
          <span className="ds-visually-hidden">{crossingWord(locale, item.crossing)}</span>
        </span>
      ) : null}
    </>
  );
  return (
    <div data-card={index} data-testid="system-card" style={place(box)}
      className={classes("system-map__card", `is-${item?.kind ?? "group"}`, !card.inside && "is-outside", hit && "is-hit", picked && "is-picked", faded && "is-faded")}>
      <button type="button" className="system-map__open" title={item?.name || item?.path || name} aria-pressed={opens ? undefined : picked} onClick={main}>
        <i className="system-map__glyph" />
        <strong>{item ? <PlaceName place={item} /> : name}</strong>
        <span className="system-map__muted" title={cardDetail(locale, card)}>
          {marks && item?.kind === "repository" ? <>
            <span aria-hidden="true">{filesWord(locale, item.files)}</span>
            <span className="ds-visually-hidden">{cardDetail(locale, card)}</span>
          </> : cardDetail(locale, card)}
        </span>
        <ImpactMarks marks={marks} single={item?.kind === "file"} />
        {opens ? null : <span className="system-map__foot">{connections}</span>}
      </button>
      {opens ? (
        <button type="button" className="system-map__foot" aria-pressed={picked} onClick={() => onPick(card.id)}
          title={text(locale, `Show connections of ${name}`, `Verbindungen von ${name} zeigen`)}>{connections}</button>
      ) : null}
    </div>
  );
}
