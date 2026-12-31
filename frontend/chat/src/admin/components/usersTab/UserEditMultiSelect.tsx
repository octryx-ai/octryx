// Inline multi-select of the user edit panel, used for a user's roles and groups.
import { useState } from "react";
import { CheckIcon, ChevronIcon } from "./userEditPanelParts";

type MultiSelectOption = { id: string; name: string };
type MultiSelectNoun = { one: string; many: string };

function selectionLabel(options: MultiSelectOption[], selectedIds: string[], noun: MultiSelectNoun): string {
  if (selectedIds.length === 0) return `No ${noun.one} assigned`;
  if (selectedIds.length > 1) return `${selectedIds.length} ${noun.many} selected`;
  return options.find((o) => o.id === selectedIds[0])?.name ?? `1 ${noun.one}`;
}

function MultiSelectDropdown({
  options,
  selectedIds,
  onToggle,
  emptyNoun,
}: {
  options: MultiSelectOption[];
  selectedIds: string[];
  onToggle: (id: string) => void;
  emptyNoun: string;
}) {
  return (
    <div className="user-edit-panel__multi-dropdown">
      {options.length === 0 ? (
        <span className="user-edit-panel__multi-empty">
          No {emptyNoun} available
        </span>
      ) : (
        options.map((g) => {
          const checked = selectedIds.includes(g.id);
          return (
            <button
              key={g.id}
              type="button"
              aria-pressed={checked}
              className={`user-edit-panel__multi-option${checked ? " user-edit-panel__multi-option--on" : ""}`}
              onClick={() => onToggle(g.id)}
            >
              <span className="user-edit-panel__multi-check">
                {checked && <CheckIcon />}
              </span>
              {g.name}
            </button>
          );
        })
      )}
    </div>
  );
}

/* ── Inline multi-select for roles and groups ────────────────── */

export function MultiSelect({
  options,
  selectedIds,
  onChange,
  noun,
}: {
  options: MultiSelectOption[];
  selectedIds: string[];
  onChange: (ids: string[]) => void;
  noun: MultiSelectNoun;
}) {
  const [open, setOpen] = useState(false);

  const toggle = (id: string) => {
    onChange(
      selectedIds.includes(id)
        ? selectedIds.filter((x) => x !== id)
        : [...selectedIds, id],
    );
  };

  const label = selectionLabel(options, selectedIds, noun);

  return (
    <div
      className="user-edit-panel__multi"
      style={{ position: "relative" }}
      onKeyDown={(event) => {
        // Escape closes the list first; the panel around it stays open.
        if (event.key !== "Escape" || !open) return;
        event.preventDefault();
        setOpen(false);
      }}
    >
      <button
        type="button"
        className="user-edit-panel__multi-trigger"
        aria-expanded={open}
        aria-label={`Choose ${noun.many}: ${label}`}
        onClick={() => setOpen((v) => !v)}
      >
        <span>{label}</span>
        <ChevronIcon />
      </button>
      {open && (
        <MultiSelectDropdown
          options={options}
          selectedIds={selectedIds}
          onToggle={toggle}
          emptyNoun={noun.many}
        />
      )}
    </div>
  );
}
