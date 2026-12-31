import { createElement, useState } from "react";

import {
  findingWhere, openFindingsView, severityLabel, SEVERITY_TONES,
} from "../../chat/workflowRun/index";
import type { ListSpec, ViewContext } from "../../foundry/contracts";
import { StandardList } from "../../foundry/StandardList";
import { StatusLabel } from "../../layout/StatusLabel";

type Finding = NonNullable<ReturnType<typeof openFindingsView>>["findings"][number];
// Two findings can be identical, so the key carries the position in the sorted list.
type FindingRow = { key: string; finding: Finding };

const SURFACES = {
  desktop: { testId: "workflow-run-open-findings", button: "decision-card__link", hint: "" },
  phone: {
    testId: "m-run-open-findings",
    button: "m-text-button",
    hint: "The run went on with these. Decide them on the pull request.",
  },
} as const;

function FindingCell({ finding }: { finding: Finding }) {
  const where = findingWhere(finding);
  return createElement(
    "div",
    { className: "review-findings__body" },
    where ? createElement("code", { className: "review-findings__place", title: finding.file }, where) : null,
    finding.summary ? createElement("p", { className: "review-findings__summary" }, finding.summary) : null,
    finding.fix ? createElement("p", { className: "review-findings__fix" }, finding.fix) : null,
  );
}

// Two columns only: place, problem and fix stack in one cell, so the table stays legible on a phone.
const LIST: ListSpec<FindingRow> = {
  title: "Open review findings",
  empty: "No open review findings.",
  keyOf: (row) => row.key,
  columns: [
    {
      id: "severity",
      label: "Severity",
      cell: ({ finding }) => createElement(StatusLabel, {
        label: severityLabel(finding.severity),
        tone: SEVERITY_TONES[finding.severity] ?? "neutral",
      }),
    },
    { id: "finding", label: "Finding", cell: ({ finding }) => createElement(FindingCell, { finding }) },
  ],
};

const SEARCHABLE_LIST: ListSpec<FindingRow> = {
  ...LIST,
  searchLabel: "Search findings",
  focusSearchOnMount: true,
  searchText: ({ finding }) => [
    severityLabel(finding.severity), finding.file, findingWhere(finding), finding.summary, finding.fix,
  ].filter(Boolean).join(" "),
};

// The review findings a run went on with: shown here, decided on the pull request.
export function FindingsView({ value, context }: { value: unknown; context: ViewContext }) {
  const [all, setAll] = useState(false);
  const view = openFindingsView(value, all);
  if (!view) return null;
  const surface = SURFACES[context.surface];
  const rows = view.findings.map((finding, index) => ({
    key: `${finding.file}:${finding.line ?? ""}:${index}`,
    finding,
  }));
  const spec = { ...(all ? SEARCHABLE_LIST : LIST), title: `Open review findings (${view.total})` };
  return createElement(
    "div",
    { className: "review-findings", "data-testid": surface.testId },
    surface.hint ? createElement("p", { className: "review-findings__hint" }, surface.hint) : null,
    // Search appears only with every row in the list; searching a folded list would miss findings.
    createElement(StandardList<FindingRow>, { spec, rows }),
    view.more
      ? createElement("button", { type: "button", className: surface.button, onClick: () => setAll(true) }, view.more)
      : null,
  );
}
