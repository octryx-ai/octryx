// The small controls the intake steps share: choice cards, chips, a comma-separated field and a part that opens.
import { useState, type ReactNode } from "react";

import { csv } from "./intakeValues";
import { useFlowText } from "../flows/flowText";

export type Choice = { key: string; title: string; hint: string; selected: boolean; onPick: () => void; icon?: ReactNode };

export function Choices({ items, columns = 3, label }: { items: Choice[]; columns?: number; label: string }) {
  return (
    <div className="work-intake__choices" role="group" aria-label={label} style={{ gridTemplateColumns: `repeat(${columns}, minmax(0, 1fr))` }}>
      {items.map((item) => (
        <button key={item.key} type="button" className={`work-intake__choice ${item.selected ? "is-selected" : ""}`}
          aria-pressed={item.selected} onClick={item.onPick}>
          <b className={item.icon ? "work-intake__source" : undefined}>{item.icon}{item.title}</b><span>{item.hint}</span>
        </button>
      ))}
    </div>
  );
}

export function Chips({ values, selected, onToggle, label, nameOf = (value) => value }: {
  values: string[]; selected: string[]; onToggle: (value: string) => void; label: string; nameOf?: (value: string) => string;
}) {
  return (
    <div className="work-intake__chips" role="group" aria-label={label}>
      {values.map((value) => (
        <button key={value} type="button" className={`work-intake__chip ${selected.includes(value) ? "is-on" : ""}`}
          aria-pressed={selected.includes(value)} onClick={() => onToggle(value)}>{nameOf(value)}</button>
      ))}
    </div>
  );
}

export function AddChip({ onAdd }: { onAdd: (value: string) => void }) {
  const { t } = useFlowText();
  const [adding, setAdding] = useState(false);
  const [value, setValue] = useState("");
  if (!adding) {
    return <button type="button" className="work-intake__chip" aria-label={t("Add a label", "Label hinzufügen")}
      onClick={() => setAdding(true)}>{t("+ add", "+ hinzufügen")}</button>;
  }
  const done = () => { if (value.trim()) onAdd(value.trim()); setValue(""); setAdding(false); };
  return <input className="work-intake__chip-input" aria-label={t("New label", "Neues Label")} autoFocus value={value}
    onChange={(event) => setValue(event.target.value)} onBlur={done}
    onKeyDown={(event) => {
      if (event.key === "Enter") done();
      // Escape leaves the field, not the drawer around it.
      if (event.key === "Escape") { event.stopPropagation(); setValue(""); setAdding(false); }
    }} />;
}

// The typed text stays as typed (a trailing comma included) while it means the same values as the draft.
export function ListField({ label, values, onChange }: { label: string; values: string[]; onChange: (values: string[]) => void }) {
  const [typed, setTyped] = useState(values.join(", "));
  const shown = csv(typed).join() === values.join() ? typed : values.join(", ");
  return (
    <label className="admin-panel__field"><span>{label}</span>
      <input value={shown} onChange={(event) => { setTyped(event.target.value); onChange(csv(event.target.value)); }} /></label>
  );
}

// `suggested` opens the part until the person opens or closes it: clearing a value never shuts it while typing.
export function IntakeMore({ title, testId, suggested = false, children }: {
  title: string; testId?: string; suggested?: boolean; children: ReactNode;
}) {
  const [chosen, setChosen] = useState<boolean | null>(null);
  return (
    <details className="work-intake__adv" data-testid={testId} open={chosen ?? suggested}
      onToggle={(event) => { if (event.target === event.currentTarget) setChosen(event.currentTarget.open); }}>
      <summary>{title}</summary>
      {children}
    </details>
  );
}
