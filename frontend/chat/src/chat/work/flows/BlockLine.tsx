// Work › Flows: a line of blocks from Start to Done, as the editor and a generated flow show it. Those who may change it
// fill the blocks' fields, move and remove blocks and add one of the kinds the server lists.
import { type ReactNode, useEffect, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import {
  addBlock, type Block, type BlockField, type BlockKind, canAdd, missingInputs, moveBlock, optionsUrl, type Option,
  queryFor, readOptions, removeBlock, shownOptions, takesQuery, WINDOWS,
} from "./flowEditorModel";
import { localKinds, localSourceTitle } from "./flowLabels";
import { say, useFlowText } from "./flowText";
import type { Locale } from "../../../i18n/index";

// A known time window reads as words; any other value shows as it is stored.
const shownValue = (value: unknown, locale: Locale) => {
  if (!value || typeof value !== "object") return String(value ?? "");
  return Object.entries(value).map(([key, item]) => {
    const known = key === "since" ? WINDOWS.find((window) => window.value === item) : undefined;
    return known ? say(locale, known.label) : `${key} ${String(item)}`;
  }).join(", ");
};

function ChoiceField({ field, value, workspaceId, startsOnChange, onChange, onOptions }: {
  field: BlockField; value: string; workspaceId: string; startsOnChange: boolean; onChange: (next: string) => void;
  onOptions: (options: Option[]) => void;
}) {
  const { locale, t } = useFlowText();
  const [options, setOptions] = useState<Option[]>([]);
  useEffect(() => {
    if (!field.optionsPath) return;
    readJson(optionsUrl(field.optionsPath, workspaceId)).then((payload) => {
      const read = readOptions(payload);
      setOptions(read);
      onOptions(read);
    }).catch(() => setOptions([]));
  }, [field.optionsPath, workspaceId, onOptions]);
  return (
    <select className="admin-users__toolbar-select" aria-label={field.label} value={value} onChange={(event) => onChange(event.target.value)}>
      <option value="">{t("Choose…", "Auswählen…")}</option>
      {shownOptions(options, startsOnChange, value).map((option) => (
        <option key={option.value} value={option.value}>
          {field.name === "source" ? localSourceTitle(option.value, option.label, locale) : option.label}
        </option>
      ))}
    </select>
  );
}

function QueryField({ field, value, takes, onChange }: {
  field: BlockField; value: Record<string, unknown>; takes: string[] | null | undefined;
  onChange: (next: Record<string, unknown>) => void;
}) {
  const { locale, t } = useFlowText();
  if (!takesQuery(takes, "since") && !takesQuery(takes, "text")) {
    return (
      <span className="work-flows__hint" data-testid="flow-editor-query-none">
        {t("Reads exactly what started the run", "Liest genau das, was den Lauf gestartet hat")}
      </span>
    );
  }
  return (
    <span className="work-flows__picker">
      {takesQuery(takes, "since") ? (
        <select className="admin-users__toolbar-select" aria-label={`${field.label}: ${t("when", "Zeitraum")}`} value={String(value.since ?? "-24h")}
          onChange={(event) => onChange({ ...value, since: event.target.value })}>
          {WINDOWS.map((window) => <option key={window.value} value={window.value}>{say(locale, window.label)}</option>)}
        </select>
      ) : null}
      {takesQuery(takes, "text") ? (
        <input className="admin-panel__input" aria-label={`${field.label}: ${t("containing", "enthält")}`} placeholder={t("Containing (optional)", "Enthält (optional)")}
          value={String(value.text ?? "")} onChange={(event) => onChange({ ...value, text: event.target.value || undefined })} />
      ) : null}
    </span>
  );
}

function BlockCard({ block, spec, index, count, missing, workspaceId, startsOnChange, mayChange, onChange, onMove, onRemove }: {
  block: Block; spec: BlockKind | undefined; index: number; count: number; missing: string[] | undefined;
  workspaceId: string; startsOnChange: boolean; mayChange: boolean; onChange: (next: Block) => void;
  onMove: (delta: -1 | 1) => void; onRemove: () => void;
}) {
  const { locale, t } = useFlowText();
  const [sources, setSources] = useState<Option[]>([]);
  const takes = sources.find((option) => option.value === block.source)?.queryFields;
  const query = (block.query as Record<string, unknown> | undefined) ?? undefined;
  // A query its source does not take (a window on what started the run) is dropped as soon as it shows: saving it fails.
  useEffect(() => {
    if (!mayChange || !query || !takes) return;
    const kept = queryFor(query, takes);
    if (Object.keys(kept).length !== Object.keys(query).length) onChange({ ...block, query: kept });
  }, [mayChange, query, takes, block, onChange]);
  return (
    <li className="flow-editor__block" data-testid="flow-editor-block">
      <strong>{spec?.title ?? block.kind}</strong>
      {mayChange ? spec?.fields.map((field) => (
        <label key={field.name} className="flow-editor__field">
          <span>{field.label}</span>
          {field.kind === "choice" ? (
            <ChoiceField field={field} value={String(block[field.name] ?? "")} workspaceId={workspaceId}
              startsOnChange={startsOnChange} onOptions={setSources}
              onChange={(next) => {
                const fields = sources.find((option) => option.value === next)?.queryFields;
                onChange(query ? { ...block, [field.name]: next, query: queryFor(query, fields) } : { ...block, [field.name]: next });
              }} />
          ) : field.kind === "query" ? (
            <QueryField field={field} value={(block[field.name] as Record<string, unknown>) ?? {}} takes={takes}
              onChange={(next) => onChange({ ...block, [field.name]: next })} />
          ) : (
            <input className="admin-panel__input" aria-label={field.label} value={String(block[field.name] ?? "")}
              onChange={(event) => onChange({ ...block, [field.name]: event.target.value })} />
          )}
        </label>
      )) : spec?.fields.map((field) => (
        <span key={field.name} className="work-flows__hint">{field.label}: {shownValue(block[field.name], locale)}</span>
      ))}
      {missing ? (
        <p className="work-flows__problem">
          {t(`Needs ${missing.join(" and ")} before it.`, `Benötigt davor ${missing.join(" und ")}.`)}
        </p>
      ) : null}
      {mayChange ? (
        <div className="work-flows__actions">
          <button type="button" className="work-area__button" disabled={index === 0} onClick={() => onMove(-1)}>{t("Move up", "Nach oben")}</button>
          <button type="button" className="work-area__button" disabled={index === count - 1} onClick={() => onMove(1)}>{t("Move down", "Nach unten")}</button>
          <button type="button" className="work-area__button" onClick={onRemove}>{t("Remove block", "Block entfernen")}</button>
        </div>
      ) : null}
    </li>
  );
}

export function BlockLine({ kinds: listed, blocks, onChange, mayChange, workspaceId, start, startsOnChange = false }: {
  kinds: BlockKind[]; blocks: Block[]; onChange: (next: Block[]) => void; mayChange: boolean; workspaceId: string;
  start?: ReactNode; startsOnChange?: boolean;
}) {
  const { locale, t } = useFlowText();
  const [adding, setAdding] = useState("");
  const kinds = localKinds(listed, locale);
  const missing = missingInputs(kinds, blocks, locale);
  const addLabel = t("Add a block", "Block hinzufügen");
  return (
    <>
      <ol className="flow-editor__line">
        {start ? <li className="flow-editor__start">{start}</li> : <li className="flow-editor__end">Start</li>}
        {blocks.map((block, index) => (
          <BlockCard key={`${block.kind}-${index}`} block={block} spec={kinds.find((kind) => kind.kind === block.kind)}
            index={index} count={blocks.length} missing={missing[index]} workspaceId={workspaceId}
            startsOnChange={startsOnChange} mayChange={mayChange}
            onChange={(next) => onChange(blocks.map((item, at) => (at === index ? next : item)))}
            onMove={(delta) => onChange(moveBlock(blocks, index, delta))} onRemove={() => onChange(removeBlock(blocks, index))} />
        ))}
        <li className="flow-editor__end">{t("Done", "Fertig")}</li>
      </ol>
      {mayChange ? (
        <div className="work-flows__actions">
          <select className="admin-users__toolbar-select" aria-label={addLabel} value={adding} onChange={(event) => setAdding(event.target.value)}>
            <option value="">{`${addLabel}…`}</option>
            {kinds.filter((kind) => canAdd(kinds, blocks, kind.kind)).map((kind) => <option key={kind.kind} value={kind.kind}>{kind.title}</option>)}
          </select>
          <button type="button" className="work-area__button" disabled={!adding} onClick={() => { onChange(addBlock(kinds, blocks, adding)); setAdding(""); }}>{t("Add", "Hinzufügen")}</button>
        </div>
      ) : null}
    </>
  );
}
