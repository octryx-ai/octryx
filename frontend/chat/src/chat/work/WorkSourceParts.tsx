import type { ReactNode } from "react";
import { textBlocks } from "./workItemDetailModel";

export function PlainText({ text: content, empty, testId }: { text: string | null | undefined; empty: string; testId?: string }) {
  const blocks = textBlocks(content);
  if (!blocks.length) return <p data-testid={testId}>{empty}</p>;
  return (
    <div className="work-detail__stack" data-testid={testId}>
      {blocks.map((block, index) =>
        block.kind === "list" ? (
          <ul key={index}>{block.items.map((entry, itemIndex) => <li key={itemIndex}>{entry}</li>)}</ul>
        ) : (
          <p key={index}>
            {block.lines.map((line, lineIndex) => (
              <span key={lineIndex}>
                {lineIndex ? <br /> : null}
                {line}
              </span>
            ))}
          </p>
        ),
      )}
    </div>
  );
}

export function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="work-detail__section">
      <h3>{title}</h3>
      {children}
    </section>
  );
}

export function KeyValue({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div className="work-detail__kv">
      <dt>{label}</dt>
      <dd>{value && value.trim() ? value : "-"}</dd>
    </div>
  );
}
