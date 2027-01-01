import type { SearchScope } from "../../../../features/workspaceKnowledge/knowledgeSearchPresenter";
import { text, useLocale } from "../../../../i18n/index";
import { scopeText } from "./searchText";

// What the next search covers, stated before it runs; the choices themselves are the Options below it.
export function KnowledgeSearchScope({ scope, searched, open, controls, onToggle }: {
  scope: SearchScope;
  searched: SearchScope | null;
  open: boolean;
  controls: string;
  onToggle: () => void;
}) {
  const locale = useLocale();
  const current = scopeText(locale, scope);
  const pending = searched !== null && scopeText(locale, searched) !== current;
  return (
    <div className="knowledge-search__scope" data-testid="search-scope">
      <span className="knowledge-search__scope-label">{text(locale, "Searches in", "Sucht in")}</span>
      <span className="knowledge-search__scope-text">{current}</span>
      <button type="button" className="knowledge-search__toggle" aria-expanded={open} aria-controls={controls} onClick={onToggle}>
        {open ? text(locale, "Hide scope options", "Suchbereich ausblenden") : text(locale, "Change scope", "Suchbereich ändern")}
      </button>
      {pending ? <span className="knowledge-search__scope-pending" data-testid="search-scope-pending">
        {text(locale, "Scope changed. Search again to apply it.", "Suchbereich geändert. Zum Anwenden erneut suchen.")}</span> : null}
    </div>
  );
}
