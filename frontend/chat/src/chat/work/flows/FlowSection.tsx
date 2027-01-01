// One part of the Flows page that opens when it is needed. `suggested` only decides until the section was opened or
// closed once: a reload never shuts a form somebody is filling in.
import { useState, type ReactNode } from "react";

export function FlowSection({ title, hint, testId, suggested = false, className = "", children }: {
  title: string; hint?: string; testId: string; suggested?: boolean; className?: string; children: ReactNode;
}) {
  const [chosen, setChosen] = useState<boolean | null>(null);
  return (
    <details className={`work-flows__section ${className}`.trim()} data-testid={testId} open={chosen ?? suggested}
      onToggle={(event) => { if (event.target === event.currentTarget) setChosen(event.currentTarget.open); }}>
      <summary className="work-flows__section-head">
        <h2>{title}</h2>
        {hint ? <span className="work-flows__hint">{hint}</span> : null}
      </summary>
      <div className="work-flows__section-body">{children}</div>
    </details>
  );
}

export function FlowMore({ title, testId, children }: { title: string; testId?: string; children: ReactNode }) {
  return (
    <details className="work-flows__more" data-testid={testId}>
      <summary>{title}</summary>
      <div className="work-flows__more-body">{children}</div>
    </details>
  );
}

export function FlowField({ label, children }: { label: string; children: ReactNode }) {
  return <label className="work-flows__field"><span>{label}</span>{children}</label>;
}
