// The words of the workflow list in both languages. English comes from the lifecycle model; German is built from the
// same facts, so both name exactly the same writes. Workflow, state, status and transition names are never translated.
import type { Locale } from "../../i18n/index";
import type { WorkWorkflowDefinition } from "../../features/work/workSyncWorkflowTypes";
import { neutralLabel, sourceStatusOf, sourceTransitionOf } from "../../features/work/syncNames";
import {
  activationConfirmation, executeWrites, isStaleRefusal, modeSwitchConfirmation, workflowMode, workflowModeLabel, workflowRefusalText,
  type Confirmation, type MappingRow, type WorkflowMode,
} from "./workflowLifecycleModel";

type Workflow = WorkWorkflowDefinition;

export const modeText = (mode: WorkflowMode, locale: Locale) =>
  locale === "de" ? (mode === "execute" ? "Schreibt in die Quelle" : "Nur Probelauf") : workflowModeLabel(mode);

const COLUMNS_DE = ["Octryx-Status", "Status in der Quelle", "Übergang beim Zurückschreiben", "Schreibt außerdem", "Schreibt zurück"];
export const mappingColumns = (locale: Locale) => (locale === "de" ? COLUMNS_DE
  : ["Octryx state", neutralLabel("source_status"), neutralLabel("source_transition"), "Also writes", "Writes back"]);

export function extrasText(workflow: Workflow, row: MappingRow, locale: Locale): string {
  if (locale !== "de") return row.extras;
  const mapping = workflow.mappings?.[row.state];
  const comment = typeof mapping?.comment_template === "string" ? mapping.comment_template.trim() : "";
  return [
    comment ? `Kommentar „${comment}“` : "",
    Array.isArray(mapping?.labels) && mapping.labels.length ? `Labels ${mapping.labels.join(", ")}` : "",
  ].filter(Boolean).join(" · ");
}

function writesDe(workflow: Workflow, row: MappingRow): string {
  const mapping = workflow.mappings[row.state];
  const status = sourceStatusOf(mapping);
  const transition = sourceTransitionOf(mapping);
  return [
    status ? `Status ${status}` : transition ? `Übergang „${transition}“` : "",
    status && transition ? `über „${transition}“` : "",
    extrasText(workflow, row, "de"),
  ].filter(Boolean).join(" · ");
}

export function modeConfirmationText(workflow: Workflow, locale: Locale): Confirmation {
  const english = modeSwitchConfirmation(workflow);
  if (locale !== "de") return english;
  const writes = executeWrites(workflow);
  if (workflowMode(workflow) === "execute") {
    return {
      ...english, title: `„${workflow.name}“ auf Probelauf umstellen?`, confirmLabel: "Auf Probelauf umstellen",
      lines: [
        "Dieser Workflow schreibt nicht mehr nach Jira: Anwenden ändert nur noch Octryx, Vorschauen funktionieren weiterhin.",
        ...(writes.length ? [`Nicht mehr geschrieben wird für: ${writes.map((row) => row.label).join(", ")}.`] : []),
      ],
    };
  }
  return {
    ...english, title: `„${workflow.name}“ auf Schreiben in Jira umstellen?`, confirmLabel: "Auf Schreiben umstellen",
    lines: writes.length ? [
      "Das Anwenden eines Übergangs schreibt dann nach Jira:",
      ...writes.map((row) => `${row.label}: ${writesDe(workflow, row)}`),
      "Jedes Anwenden braucht weiterhin eine eigene Vorschau und Bestätigung.",
    ] : ["Noch kein Status dieses Workflows schreibt nach Jira zurück. Es wird nichts geschrieben, bis eine Zuordnung das Zurückschreiben aktiviert."],
  };
}

export function activationConfirmationText(workflow: Workflow, locale: Locale): Confirmation {
  const english = activationConfirmation(workflow);
  if (locale !== "de") return english;
  const execute = workflowMode(workflow) === "execute";
  if (workflow.is_active) {
    return {
      ...english, title: `„${workflow.name}“ deaktivieren?`, confirmLabel: "Deaktivieren",
      lines: [
        "Einträge lassen sich damit nicht mehr verschieben: Vorschau und Anwenden werden abgelehnt, bis er wieder aktiv ist.",
        ...(execute ? ["Er schreibt nach Jira; darüber wird Jira dann nicht mehr beschrieben."] : []),
      ],
    };
  }
  return {
    ...english, title: `„${workflow.name}“ aktivieren?`, confirmLabel: "Aktivieren",
    lines: [execute ? "Einträge lassen sich damit wieder verschieben, und das Anwenden schreibt nach Jira."
      : "Einträge lassen sich damit wieder verschieben; er zeigt nur Vorschauen und schreibt nichts nach Jira."],
  };
}

export function refusalText(error: unknown, locale: Locale): string {
  if (locale !== "de") return workflowRefusalText(error);
  const known = error && typeof error === "object" ? (error as { message?: unknown; status?: unknown }) : null;
  if (known?.status === 403) return "Du darfst die Workflows dieses Workspace nicht ändern (dafür braucht es Admin oder Owner des Workspace).";
  if (isStaleRefusal(error)) {
    return "Nicht gespeichert: Dieser Workflow wurde geändert, nachdem diese Seite ihn geladen hat. Die Liste wurde neu geladen; prüfe ihn und bestätige erneut.";
  }
  return typeof known?.message === "string" && known.message ? `Nicht gespeichert: ${known.message}` : "Die Änderung wurde nicht gespeichert.";
}
