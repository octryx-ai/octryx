import { useLocale } from "../../i18n/index";
import { useCanManageWork } from "./workAccess";
import { WORK_MANAGER_ACTIONS, workEmptyStateFor, type WorkEmptyAction, type WorkListGap } from "./workEmptyStates";

export type WorkEmptyProps = { gap?: WorkListGap; onEmptyAction?: (action: WorkEmptyAction) => void };

export function WorkEmptyState({ hasIntakes, gap, onAction }: {
  hasIntakes: boolean;
  gap: WorkListGap;
  onAction?: (action: WorkEmptyAction) => void;
}) {
  const locale = useLocale();
  const canManage = useCanManageWork();
  const content = workEmptyStateFor(hasIntakes, gap, locale);
  const actions = content.actions.filter((entry) => canManage || !WORK_MANAGER_ACTIONS.includes(entry.action));
  return (
    <div className="work-empty" data-testid="work-empty" data-gap={gap}>
      <div className="work-empty__eyebrow">{content.eyebrow}</div>
      <h2>{content.title}</h2>
      <p>{content.body}</p>
      {onAction && actions.length ? (
        <div className="work-empty__actions">
          {actions.map((entry, index) => (
            <button key={entry.action} type="button"
              className={`work-area__button${index === 0 ? " work-area__button--primary" : ""}`}
              onClick={() => onAction(entry.action)}>
              {entry.label}
            </button>
          ))}
        </div>
      ) : null}
    </div>
  );
}
