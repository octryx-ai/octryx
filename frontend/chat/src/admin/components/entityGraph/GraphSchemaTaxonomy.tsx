import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";
import {
  layerTitle, schemaMatcher, schemaTitle, statusLabel, type Pair, type SchemaClass, type Taxonomy, type ViewProps,
} from "./graphSchemaModel";

function CycleNote({ taxonomy, locale }: { taxonomy: Taxonomy; locale: Locale }) {
  const total = taxonomy.cyclic_count ?? 0;
  if (!total) return null;
  const unlisted = total - taxonomy.pairs.filter(pair => pair.cyclic).length;
  const count = formatLocaleNumber(locale, total);
  const missing = formatLocaleNumber(locale, unlisted);
  return <p>{text(locale,
    `${count} category ${total === 1 ? "pair forms" : "pairs form"} a cycle, so the direction of the hierarchy is unclear there.`,
    `${count} ${total === 1 ? "Kategoriepaar bildet" : "Kategoriepaare bilden"} einen Zyklus; die Richtung der Hierarchie ist dort unklar.`)}
  {unlisted > 0 && text(locale, ` ${missing} of them ${unlisted === 1 ? "is" : "are"} not listed.`,
    ` ${missing} davon ${unlisted === 1 ? "ist" : "sind"} nicht aufgeführt.`)}</p>;
}

function CategoryPairs({ taxonomy, pairs, locale }: { taxonomy: Taxonomy; pairs: Pair[]; locale: Locale }) {
  const number = (value: number) => formatLocaleNumber(locale, value);
  const sorted = [...pairs].sort((a, b) => Number(Boolean(b.cyclic)) - Number(Boolean(a.cyclic)));
  const listed = number(taxonomy.pairs.length);
  const distinct = number(taxonomy.distinct);
  return <div>
    <h4>{taxonomy.basis === "source_evidence" ? text(locale, "Categories of matching records", "Kategorien der passenden Datensätze")
      : text(locale, "Category hierarchy", "Kategorienhierarchie")}
      {" · "}{distinct}</h4>
    <CycleNote taxonomy={taxonomy} locale={locale} />
    {taxonomy.distinct > taxonomy.pairs.length && <p>{text(locale, `The answer lists ${listed} of ${distinct} pairs.`,
      `Die Antwort enthält ${listed} von ${distinct} Paaren.`)}</p>}
    {sorted.map(pair => <details key={JSON.stringify([pair.parent, pair.child])}>
      <summary>{pair.parent} → {pair.child} {pair.cyclic && <em className="kg-schema__flag">{text(locale, "Cyclic", "Zyklisch")}</em>}
        {" "}<strong>{number(pair.count)}</strong></summary>
      <p>{statusLabel(pair.status, locale)}{pair.ambiguous ? text(locale, " · Multiple parents", " · Mehrere Oberkategorien") : ""}</p>
      {pair.example && <p>{pair.example.citation}</p>}
    </details>)}
  </div>;
}

function ClassEntry({ item, query, locale }: { item: SchemaClass; query: string; locale: Locale }) {
  const number = (value: number) => formatLocaleNumber(locale, value);
  const label = <>{schemaTitle(item.type)} <strong>{number(item.count)}</strong></>;
  if (!item.facets.length && !item.labels?.length) return <div className="kg-schema__leaf">{label}</div>;
  const neighbours = number(item.count - item.matches);
  return <details>
    <summary>{label}</summary>
    {query && <p>{text(locale, `${number(item.matches)} matching labels · ${neighbours} direct neighbours`,
      `${number(item.matches)} passende Bezeichnungen · ${neighbours} direkte Nachbarn`)}</p>}
    {item.labels?.map(name => <p key={name}>{name}</p>)}
    {item.facets.map(facet => <div key={facet.field} className="kg-schema__facet">
      <b>{schemaTitle(facet.field)} · {number(facet.distinct)}</b>
      {facet.values.map(value => <p key={value.name}>{value.name} · {number(value.count)}</p>)}
      {facet.distinct > facet.values.length && <small>{text(locale, `Showing the ${facet.values.length} most common values`,
        `Die ${facet.values.length} häufigsten Werte`)}</small>}
    </div>)}
  </details>;
}

export function TaxonomyView({ data, view, locale, onView }: ViewProps) {
  const matches = schemaMatcher(view.term);
  const term = view.term.trim();
  const pairs = data.taxonomy?.pairs.filter(pair => matches([pair.parent, pair.child])) ?? [];
  const sources = data.sources.filter(source => matches([source.family]));
  const classes = data.classes.filter(item => matches([item.type, item.layer, ...(item.labels ?? [])]));
  const layers = Array.from(new Set(classes.map(item => item.layer)));
  return <>
    <input type="search" className="admin-panel__input" aria-label={text(locale, "Filter categories", "Kategorien filtern")}
      placeholder={text(locale, "Filter categories, classes or sources", "Kategorien, Klassen oder Quellen filtern")}
      value={view.term} onChange={e => onView({ term: e.target.value })} />
    {term && !pairs.length && !sources.length && !classes.length ? <p role="status">
      {text(locale, `Nothing here matches “${term}”.`, `Hier passt nichts zu „${term}“.`)}{" "}
      <button type="button" className="admin-panel__action-btn" onClick={() => onView({ term: "" })}>
        {text(locale, "Clear filter", "Filter löschen")}</button></p> : null}
    <div className="kg-schema__columns">
      {sources.length || !term ? <div>
        <h4>{data.query ? text(locale, "Text mentions", "Texterwähnungen") : text(locale, "Sources", "Quellen")}</h4>
        {sources.map(source => <details key={source.family}>
          <summary>{schemaTitle(source.family)} <strong>{formatLocaleNumber(locale, source.count)}</strong></summary>
          {Object.entries(source.formats).map(([format, count]) => <p key={format}>{format} · {formatLocaleNumber(locale, count)}</p>)}
        </details>)}
      </div> : null}
      {data.taxonomy && pairs.length ? <CategoryPairs taxonomy={data.taxonomy} pairs={pairs} locale={locale} /> : null}
      {layers.map(layer => <div key={layer}>
        <h4>{layerTitle(layer, locale)}</h4>
        {classes.filter(item => item.layer === layer).map(item =>
          <ClassEntry key={item.type} item={item} query={data.query} locale={locale} />)}
      </div>)}
    </div>
  </>;
}
