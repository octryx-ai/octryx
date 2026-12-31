import { useRef, type ReactNode } from "react";

type AccessCardProps = {
  title: string;
  badge: string;
  description: string;
  addLabel: string;
  onAdd: () => void;
  children: ReactNode;
};

export function AccessCard({ title, badge, description, addLabel, onAdd, children }: AccessCardProps) {
  return (
    <section className="project-access__card">
      <div className="project-access__card-header">
        <div>
          <div className="project-access__card-title">
            <strong>{title}</strong>
            <span className="admin-panel__badge admin-panel__badge--inactive">{badge}</span>
          </div>
          <p className="admin-panel__hint">{description}</p>
        </div>
        <button type="button" className="admin-panel__action-btn" onClick={onAdd}>
          {addLabel}
        </button>
      </div>
      <div className="admin-panel__table-wrap">{children}</div>
    </section>
  );
}

// Removing a row removes its focused button, so the focus moves on first: to the next row's first control (its Remove
// may become disabled) or, after the last row, to the card's first button, Add.
function focusPastRow(button: HTMLButtonElement | null) {
  const next = button?.closest("tr")?.nextElementSibling?.querySelector<HTMLElement>("select, input, button")
    ?? button?.closest(".project-access__card")?.querySelector<HTMLElement>("button");
  next?.focus();
}

export function RemoveButton({ label, disabled, onClick }: { label: string; disabled: boolean; onClick: () => void }) {
  const ref = useRef<HTMLButtonElement>(null);
  return (
    <button
      ref={ref}
      type="button"
      className="admin-panel__danger-btn"
      onClick={() => {
        focusPastRow(ref.current);
        onClick();
      }}
      disabled={disabled}
      aria-label={label}
    >
      Remove
    </button>
  );
}

export type RowsProps<T> = {
  rows: T[];
  onUpdate: (key: string, patch: Partial<T>) => void;
  onRemove: (key: string) => void;
  onAdd: () => void;
};
