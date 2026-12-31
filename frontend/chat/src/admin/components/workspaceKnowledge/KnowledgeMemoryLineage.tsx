import { text, useLocale } from "../../../i18n/index";
import type { Locale } from "../../../i18n/index";
import type { MemoryItem } from "./memoryApi";
import { lineageOf } from "./memoryHistoryModel";

const LABEL_CHARS = 80;

function label(locale: Locale, item: MemoryItem): string {
  const wording = item.text?.trim() ?? "";
  if (!wording) return text(locale, "text erased", "Text gelöscht");
  return wording.length > LABEL_CHARS ? `${wording.slice(0, LABEL_CHARS).trimEnd()}…` : wording;
}

// The versions before and after one memory; each opens that entry in the list.
export function KnowledgeMemoryLineage({ item, items, onSelect }: {
  item: MemoryItem; items: MemoryItem[]; onSelect: (id: string) => void;
}) {
  const locale = useLocale();
  const { successor } = lineageOf(item, items);
  const missing = item.state === "superseded" && !successor;
  if (!successor && !item.supersedes_id && !missing) return null;
  return (
    <div className="knowledge-memory__links">
      {successor ? <button type="button" className="knowledge-memory__link" data-testid="memory-successor"
        onClick={() => onSelect(successor.id)}>{text(locale, "Replaced by:", "Ersetzt durch:")} {label(locale, successor)}</button> : null}
      {missing ? <span className="admin-panel__muted">{text(locale, "Replaced; its newer version is not in this list.",
        "Ersetzt; die neuere Version ist nicht in dieser Liste.")}</span> : null}
      {item.supersedes_id ? <button type="button" className="knowledge-memory__link" data-testid="memory-predecessor"
        onClick={() => onSelect(item.supersedes_id ?? "")}>{text(locale, "Show the version it replaced", "Ersetzte Version anzeigen")}</button> : null}
    </div>
  );
}
