import { useMemo, useState, type ReactNode, type RefObject } from "react";
import { formatLocaleNumber, text, useLocale } from "../../../i18n/index";
import { PlaceName } from "./RepositoryName";
import { fileKey, lineage, linksOfFile, type Place, type SystemFile, type SystemLink, type SystemModel } from "./systemMapModel";
import { touches, type Scene, type SceneLine } from "./systemMapScene";
import { cardName, dependenciesWord, evidenceWord, placeDetail, placeName, relationsWord, revisionWord, usesWord } from "./systemMapWords";

const LIST_SIZE = 6;

export function Details({ heading, model, scene, picked, onInspect, onOpen, onPick }: {
  heading: RefObject<HTMLHeadingElement>; model: SystemModel; scene: Scene; picked: string | null;
  onInspect: (file: SystemFile) => void; onOpen: (place: Place) => void; onPick: (id: string | null) => void;
}) {
  const locale = useLocale();
  const line = scene.lines.find((item) => item.id === picked);
  const card = scene.cards.find((item) => item.id === picked);
  const chosen = model.places.get(picked ?? "");
  const file = chosen?.file ?? null;
  const links = useMemo(() => (file ? linksOfFile(model, file.id) : line?.links ?? null), [model, file, line]);
  const nameOf = (id: string) => {
    const found = scene.cards.find((item) => item.id === id);
    return found ? cardName(locale, found) : "";
  };
  const lines = card ? scene.lines.filter((item) => touches(item, card.id)) : scene.lines;
  const title = line ? `${nameOf(line.from)} → ${nameOf(line.to)}`
    : chosen ? placeName(locale, chosen) : card ? cardName(locale, card) : text(locale, "Connections in this view", "Verbindungen in dieser Ansicht");
  const none = text(locale, "No dependencies recorded here.", "Hier sind keine Abhängigkeiten erfasst.");

  return (
    <section className="system-map__details" aria-label={text(locale, "Details", "Details")}>
      <h3 ref={heading} tabIndex={-1}>{title}</h3>
      {chosen?.path ? <code>{chosen.path}</code> : null}
      {line ? <Evidence line={line} /> : null}
      {chosen ? <p className="system-map__muted">{usesWord(locale, chosen)}</p> : null}
      {line || card || chosen ? (
        <div className="system-map__actions">
          {file ? (
            <button type="button" className="system-map__button system-map__button--main" onClick={() => onInspect(file)}>
              {text(locale, "Inspect file", "Datei untersuchen")}
            </button>
          ) : null}
          <button type="button" className="system-map__button" onClick={() => onPick(null)}>
            {text(locale, "Show all connections", "Alle Verbindungen zeigen")}
          </button>
        </div>
      ) : null}
      {links ? (links.length ? (
        <Paged items={links} label={text(locale, "Dependencies", "Abhängigkeiten")}>
          {(link) => <LinkRow link={link} model={model} current={file?.id} onOpen={onOpen} />}
        </Paged>
      ) : <p className="system-map__muted">{none}</p>) : lines.length ? (
        <Paged items={lines} label={text(locale, "Connections", "Verbindungen")}>
          {(item) => (
            <button type="button" className="system-map__row" onClick={() => onPick(item.id)}>
              <strong>{nameOf(item.from)} → {nameOf(item.to)}</strong>
              <Evidence line={item} />
            </button>
          )}
        </Paged>
      ) : <p className="system-map__muted">{none}</p>}
    </section>
  );
}

function Evidence({ line }: { line: Pick<SceneLine, "verified" | "count"> }) {
  const locale = useLocale();
  return (
    <span className="system-map__evidence">
      <i className={line.verified ? "system-map__key" : "system-map__key is-uncertain"} />
      {evidenceWord(locale, line.verified)} · {dependenciesWord(locale, line.count)}
    </span>
  );
}

function LinkRow({ link, model, current, onOpen }: { link: SystemLink; model: SystemModel; current?: string; onOpen: (place: Place) => void }) {
  const locale = useLocale();
  const end = (id: string) => {
    const item = model.places.get(fileKey(id));
    if (!item) return null;
    return id === current ? <strong className="system-map__self">{item.label}</strong> : <PlaceButton place={item} model={model} onOpen={onOpen} />;
  };
  return (
    <div className="system-map__link">
      {end(link.source)}
      <span className="system-map__relation"><span aria-hidden="true">↓ </span>{relationsWord(locale, link)}</span>
      {end(link.target)}
      <Evidence line={link} />
    </div>
  );
}

export function PlaceButton({ place: item, model, onOpen }: { place: Place; model: SystemModel; onOpen: (place: Place) => void }) {
  const locale = useLocale();
  const repository = lineage(item).at(-2)?.name;
  const several = model.root.children.length > 1;
  const detail = item.kind === "repository" ? placeDetail(locale, item, true)
    : several ? `${repository} · ${revisionWord(locale, item.revision)} · ${item.path}` : item.path;
  return (
    <button type="button" className="system-map__row" title={item.name || item.path || item.label} onClick={() => onOpen(item)}>
      <strong><PlaceName place={item} /></strong>
      <span className="system-map__muted">{detail}</span>
    </button>
  );
}

export function Paged<T>({ items, label, children }: { items: T[]; label: string; children: (item: T) => ReactNode }) {
  const [wanted, setPage] = useState(0);
  const page = Math.min(wanted, Math.max(0, Math.ceil(items.length / LIST_SIZE) - 1));
  const start = page * LIST_SIZE;
  return (
    <>
      <ul className="system-map__list" aria-label={label}>
        {items.slice(start, start + LIST_SIZE).map((item, index) => <li key={start + index}>{children(item)}</li>)}
      </ul>
      <Pager total={items.length} size={LIST_SIZE} page={page} onPage={setPage} label={label} />
    </>
  );
}

export function Pager({ total, size, page, onPage, label }: { total: number; size: number; page: number; onPage: (page: number) => void; label: string }) {
  const locale = useLocale();
  if (total <= size) return null;
  const number = (value: number) => formatLocaleNumber(locale, value);
  const step = (name: string, sign: string, to: number, disabled: boolean) => (
    // aria-disabled keeps the keyboard focus on the button at either end.
    <button type="button" className="system-map__button" aria-label={name} title={name} aria-disabled={disabled || undefined}
      onClick={() => { if (!disabled) onPage(to); }}>{sign}</button>
  );
  return (
    <div className="system-map__pager" role="group" aria-label={label}>
      {step(text(locale, "Previous page", "Vorherige Seite"), "‹", page - 1, page === 0)}
      <span role="status">{`${number(page * size + 1)}–${number(Math.min(total, (page + 1) * size))} / ${number(total)}`}</span>
      {step(text(locale, "Next page", "Nächste Seite"), "›", page + 1, (page + 1) * size >= total)}
    </div>
  );
}
