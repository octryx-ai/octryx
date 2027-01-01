import { normalizeTurnDiff, summarizeTurnDiffEntry, turnDiffBadgeTone } from "./traceTurnDiff";

type DiffKind = "command" | "file" | "policy";
type DiffEntry = Record<string, unknown>;

/** The words of one entry: its title, the quieter detail beside it and the badge's value. */
type DiffEntryView = { title: string; detail: string | null; status: unknown; fallbackStatus: string };

const SECTIONS: Record<DiffKind, { label: string; icon: string; keyPart: string }> = {
  command: { label: "Commands", icon: ">_", keyPart: "cmd" },
  file: { label: "File changes", icon: "#", keyPart: "file" },
  policy: { label: "Policy events", icon: "!", keyPart: "policy" },
};

function diffEntryView(kind: DiffKind, entry: DiffEntry): DiffEntryView {
  const summary = summarizeTurnDiffEntry(entry, kind);
  if (kind === "command") {
    return { title: summary, detail: entry.cwd ? `cwd ${String(entry.cwd)}` : null, status: entry.status, fallbackStatus: "command" };
  }
  if (kind === "file") {
    return {
      title: String(entry.path || summary), detail: entry.details ? String(entry.details) : null,
      status: entry.action, fallbackStatus: "change",
    };
  }
  return { title: summary, detail: entry.reason ? String(entry.reason) : null, status: entry.action, fallbackStatus: "policy" };
}

function TurnDiffItem({ kind, entry }: { kind: DiffKind; entry: DiffEntry }) {
  const { title, detail, status, fallbackStatus } = diffEntryView(kind, entry);
  return (
    <div className="trace-turn-diff__item">
      <span className="trace-turn-diff__item-icon" aria-hidden="true">
        {SECTIONS[kind].icon}
      </span>
      <div className="trace-turn-diff__item-copy">
        <strong>{title}</strong>
        {detail !== null ? <span className="trace-turn-diff__subtle">{detail}</span> : null}
      </div>
      <span
        className={`trace-turn-diff__badge trace-turn-diff__badge--${turnDiffBadgeTone(String(status || ""))}`}
      >
        {String(status || fallbackStatus)}
      </span>
    </div>
  );
}

function TurnDiffGroup({ kind, entries, keyPrefix }: { kind: DiffKind; entries: DiffEntry[]; keyPrefix: string }) {
  if (!entries.length) return null;
  const { label, keyPart } = SECTIONS[kind];
  return (
    <div className={`trace-turn-diff__section trace-turn-diff__section--${kind}`}>
      <div className="trace-turn-diff__label">{label}</div>
      {entries.map((entry, index) => (
        <TurnDiffItem key={`${keyPrefix}-${keyPart}-${index}`} kind={kind} entry={entry} />
      ))}
    </div>
  );
}

export function TraceTurnDiffSection({
  turnDiff,
  className = "trace-turn-diff",
  keyPrefix = "trace",
}: {
  turnDiff?: Record<string, unknown> | null;
  className?: string;
  keyPrefix?: string;
}) {
  const { commands, fileChanges, policyEvents } = normalizeTurnDiff(turnDiff);
  if (!commands.length && !fileChanges.length && !policyEvents.length) {
    return null;
  }

  return (
    <section className={className}>
      <div className="trace-turn-diff__header">Execution diff</div>
      <TurnDiffGroup kind="command" entries={commands} keyPrefix={keyPrefix} />
      <TurnDiffGroup kind="file" entries={fileChanges} keyPrefix={keyPrefix} />
      <TurnDiffGroup kind="policy" entries={policyEvents} keyPrefix={keyPrefix} />
    </section>
  );
}
