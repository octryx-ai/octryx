import { formatLocaleNumber, text, type Locale } from "../../../i18n/index";
import {
  ruleStatus, schemaMatcher, schemaTitle, statusLabel, VIOLATION, type Relation, type RelationRules, type Schema, type ViewProps,
} from "./graphSchemaModel";

type Inspect = (id: string) => void;

function RulesNote({ rules, locale }: { rules?: RelationRules; locale: Locale }) {
  if (rules?.state === "not_configured") {
    return <p>{text(locale, "No relation rules are configured. Relationships are shown as observed and have not been checked.",
      "Es sind keine Beziehungsregeln eingerichtet. Beziehungen werden wie beobachtet gezeigt und wurden nicht geprüft.")}</p>;
  }
  if (rules?.state !== "configured") return null;
  const count = formatLocaleNumber(locale, rules.count);
  return <p>{text(locale, `Checked against ${count} relation ${rules.count === 1 ? "rule" : "rules"}.`,
    `Geprüft anhand von ${count} ${rules.count === 1 ? "Beziehungsregel" : "Beziehungsregeln"}.`)}</p>;
}

function RelationPattern({ row, status, open, locale, onOpen, inspect }: {
  row: Relation; status: string; open: boolean; locale: Locale; onOpen: (open: boolean) => void; inspect: Inspect;
}) {
  const { source, relation, target, count, example } = row;
  const label = statusLabel(status, locale);
  return <details open={open} onToggle={event => onOpen(event.currentTarget.open)}>
    <summary>{schemaTitle(source)} <span>→ {schemaTitle(relation)} →</span> {schemaTitle(target)}{" "}
      {status === VIOLATION ? <em className="kg-schema__flag">{label}</em> : <small className="kg-schema__status">{label}</small>}
      {" "}<strong>{formatLocaleNumber(locale, count)}</strong></summary>
    <p>{text(locale, "Rule status", "Regelstatus")} · {label}</p>
    {example ? <div className="kg-schema__example">
      <p>{example.from} → {schemaTitle(relation)} → {example.to}</p>
      <p>{example.citation}</p>
      <button type="button" className="admin-panel__action-btn" onClick={() => inspect(example.node_id)}>
        {text(locale, "Explore source node", "Ausgangsknoten erkunden")}</button>
    </div> : <p>{text(locale, "No example available.", "Kein Beispiel verfügbar.")}</p>}
  </details>;
}

function NoRelations({ data, locale }: { data: Schema; locale: Locale }) {
  return <p role="status">{data.query
    ? text(locale, "No cited structured relationships touch a matching entity. Text mentions alone do not establish a relationship.",
      "Keine belegte strukturierte Beziehung betrifft eine passende Entität. Texterwähnungen allein belegen keine Beziehung.")
    : text(locale, "No cited relationships available.", "Keine belegten Beziehungen verfügbar.")}</p>;
}

function PatternFilters({ statuses, view, locale, onView }: Omit<ViewProps, "data"> & { statuses: string[] }) {
  return <>
    <input type="search" className="admin-panel__input" aria-label={text(locale, "Filter relationship types", "Beziehungstypen filtern")}
      placeholder={text(locale, "Filter classes, relationships or examples", "Klassen, Beziehungen oder Beispiele filtern")}
      value={view.term} onChange={e => onView({ term: e.target.value })} />
    <select className="admin-panel__input kg-schema__rule" aria-label={text(locale, "Rule status", "Regelstatus")} value={view.rule}
      onChange={e => onView({ rule: e.target.value })}>
      <option value="">{text(locale, "All rule statuses", "Alle Regelstatus")}</option>
      {statuses.map(status => <option key={status} value={status}>{statusLabel(status, locale)}</option>)}
    </select>
  </>;
}

export function OntologyView({ data, view, locale, onView, inspect }: ViewProps & { inspect: Inspect }) {
  const { term, rule, useRecords, open } = view;
  const records = data.term_evidence;
  const fromRecords = Boolean(records?.relations.length && (useRecords || !data.relations.length));
  const relations = fromRecords && records ? records.relations : data.relations;
  if (!relations.length) return <NoRelations data={data} locale={locale} />;
  const ontology = fromRecords ? records?.ontology : data.ontology;
  const checked = relations.map(row => ({ row, status: ruleStatus(row, ontology), key: [row.source, row.relation, row.target].join("/") }));
  const statuses = Array.from(new Set([...checked.map(item => item.status), ...(rule ? [rule] : [])])).sort();
  const matches = schemaMatcher(term);
  const rows = checked.filter(({ row, status }) => (!rule || status === rule)
    && matches([row.source, row.relation, row.target, row.example?.from || "", row.example?.to || ""]))
    .sort((a, b) => Number(b.status === VIOLATION) - Number(a.status === VIOLATION));
  const setOpen = (key: string, isOpen: boolean) => {
    if (open.includes(key) !== isOpen) onView({ open: isOpen ? [...open, key] : open.filter(item => item !== key) });
  };
  const shown = formatLocaleNumber(locale, rows.length);
  const total = formatLocaleNumber(locale, relations.length);
  return <>
    {records?.relations.length && data.relations.length ? <button type="button" className="admin-panel__action-btn" aria-pressed={fromRecords}
      onClick={() => onView({ useRecords: !fromRecords })}>{fromRecords ? text(locale, "Show matching labels", "Passende Bezeichnungen zeigen")
        : text(locale, "Show matching records", "Passende Datensätze zeigen")}</button> : null}
    {fromRecords && <p>{text(locale, "Relationships from records mentioning the search text. The search text itself is not an endpoint.",
      "Beziehungen aus Datensätzen, die den Suchtext erwähnen. Der Suchtext selbst ist kein Endpunkt.")}</p>}
    <PatternFilters statuses={statuses} view={view} locale={locale} onView={onView} />
    <span role="status"> {text(locale, `${shown} of ${total} patterns`, `${shown} von ${total} Mustern`)}</span>
    <RulesNote rules={ontology?.relation_rules} locale={locale} />
    {rows.length ? null : <p>{text(locale, "No pattern matches these filters.", "Kein Muster passt zu diesen Filtern.")}{" "}
      <button type="button" className="admin-panel__action-btn" onClick={() => onView({ term: "", rule: "" })}>
        {text(locale, "Reset filters", "Filter zurücksetzen")}</button></p>}
    {rows.map(({ row, status, key }) => <RelationPattern key={key} row={row} status={status} open={open.includes(key)} locale={locale}
      onOpen={isOpen => setOpen(key, isOpen)} inspect={inspect} />)}
  </>;
}
