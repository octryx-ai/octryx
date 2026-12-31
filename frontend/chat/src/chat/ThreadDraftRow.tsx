import { text, useLocale } from "../i18n/index";

export function ThreadDraftRow({ onSelect }: { onSelect: () => void }) {
  const locale = useLocale();
  return (
    <div className="thread-node" role="treeitem" aria-selected="true">
      <div className="thread-node__row">
        <button
          type="button"
          className="thread-card thread-card--active thread-card--draft"
          onClick={onSelect}
        >
          <div className="thread-card__header">
            <div className="thread-card__title-line">
              <span className="thread-status" aria-hidden="true" />
              <span className="thread-card__title-text">{text(locale, "New chat", "Neuer Chat")}</span>
              <span className="thread-card__draft-tag">{text(locale, "Draft", "Entwurf")}</span>
            </div>
          </div>
        </button>
      </div>
    </div>
  );
}
