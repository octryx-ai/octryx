import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { effective } from "./confluencePagePickerModel";
import type { Choice, PageNode, PickerState } from "./confluencePagePickerModel";
import { levelError, levelKey } from "./confluencePageTreeApi";
import type { Level } from "./confluencePageTreeApi";

type Props = {
  space: string;
  node: PageNode;
  state: PickerState;
  levels: Record<string, Level>;
  open: Record<string, boolean>;
  onToggle: (space: string, pageId: string) => void;
  onMore: (space: string, parent: string | null) => void;
  onChoose: (pageId: string, choice: Choice | null) => void;
};

const choiceOptions = (locale: Locale): Array<{ value: Choice | ""; label: string }> => [
  { value: "", label: t(locale, "As above", "Wie übergeordnet") },
  { value: "subtree", label: t(locale, "Page and all below", "Seite und alle darunter") },
  { value: "page", label: t(locale, "This page only", "Nur diese Seite") },
  { value: "excluded", label: t(locale, "Excluded (with all below)", "Ausgeschlossen (mit allen darunter)") },
];

// One page of the tree: its choice, whether it is readable (and whether that is inherited), and, when opened, its
// child pages, loaded on demand one level at a time.
export function ConfluencePageTreeNode({ space, node, state, levels, open, onToggle, onMore, onChoose }: Props) {
  const locale = useLocale();
  const key = levelKey(space, node.id);
  const level = levels[key];
  const isOpen = Boolean(open[key]);
  const result = effective(state, node.id);
  return (
    <li className="page-picker__node" data-page-id={node.id}>
      <div className="page-picker__row">
        <button type="button" className="page-picker__toggle" aria-expanded={isOpen}
          aria-label={t(locale, `${isOpen ? "Close" : "Open"} ${node.title}`, `${node.title} ${isOpen ? "schliessen" : "öffnen"}`)} onClick={() => onToggle(space, node.id)}>
          {isOpen ? "▾" : "▸"}
        </button>
        <span className="page-picker__title">{node.title}</span>
        <span className={`page-picker__state page-picker__state--${result.included ? "in" : "out"}`}
          data-testid={`page-state-${node.id}`}>
          {result.included ? t(locale, "Readable", "Lesbar") : t(locale, "Not readable", "Nicht lesbar")}{result.inherited ? t(locale, " · inherited", " · geerbt") : ""}
        </span>
        <select className="page-picker__choice" aria-label={t(locale, `Choice for ${node.title}`, `Auswahl für ${node.title}`)}
          value={state.choices[node.id] ?? ""}
          onChange={(event) => onChoose(node.id, (event.target.value || null) as Choice | null)}>
          {choiceOptions(locale).map((choice) => <option key={choice.value} value={choice.value}>{choice.label}</option>)}
        </select>
      </div>
      {isOpen ? (
        <div className="page-picker__children">
          {level?.error ? <p className="security-field-hint security-field-hint--error" role="alert">{levelError(level.error, locale)}</p> : null}
          {level?.pages.length ? (
            <ul className="page-picker__list">
              {level.pages.map((child) => (
                <ConfluencePageTreeNode key={child.id} space={space} node={child} state={state} levels={levels}
                  open={open} onToggle={onToggle} onMore={onMore} onChoose={onChoose} />
              ))}
            </ul>
          ) : level && !level.loading && !level.error ? <p className="admin-panel__hint">{t(locale, "No child pages.", "Keine untergeordneten Seiten.")}</p> : null}
          {level?.loading ? <p className="admin-panel__hint">{t(locale, "Loading…", "Wird geladen…")}</p> : null}
          {level?.nextStart !== null && level?.nextStart !== undefined && !level.loading ? (
            <button type="button" className="admin-panel__action-btn" onClick={() => onMore(space, node.id)}>
              {t(locale, "More pages", "Weitere Seiten")}
            </button>
          ) : null}
        </div>
      ) : null}
    </li>
  );
}
