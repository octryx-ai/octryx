// English and German text of the message settings: workflow, model, thinking and where the message runs.
// Names of workflows, models, devices and folders are data and stay as they are.
import type { WorkflowProposalView } from "../../chatDecisionTypes";
import type { WorkflowOption } from "../../chatOptionTypes";
import { THINKING_SWITCH_TITLES, thinkingLevelLabel, type ThinkingLevel } from "../../features/composer/thinkingSwitch";
import { text, type Locale } from "../../i18n/index";
import { AUTOMATIC_LABEL, automaticWorkflowChip, workflowChipText } from "./automaticWorkflow";
import { workflowClassLabel, workflowOptionTitle, workflowStepsText } from "./workflowClass";

const PLATFORM_NO_WORKFLOW_TITLE = "No workflow";

const THINKING_DE: Record<ThinkingLevel, { label: string; title: string }> = {
  off: { label: "Aus", title: "Denken aus: direkt antworten" },
  light: { label: "Kurz", title: "Kurz: vor der Antwort kurz nachdenken" },
  deep: { label: "Gründlich", title: "Gründlich: vor der Antwort länger nachdenken" },
};

const CLASS_LABELS_DE: Record<string, string> = { read_only: "Nur lesen", change: "Änderung", deliver: "Auslieferung" };

export function choiceCopy(locale: Locale) {
  const t = (english: string, german: string) => text(locale, english, german);
  return {
    settings: t("Message settings", "Nachrichteneinstellungen"),
    workflow: "Workflow",
    workflows: "Workflows",
    model: t("Model", "Modell"),
    thinking: t("Thinking", "Denken"),
    runsOn: t("Runs on", "Läuft auf"),
    folder: t("Folder", "Ordner"),
    profile: t("Profile", "Profil"),
    server: "Server",
    yourDevice: t("Your device", "Eigenes Gerät"),
    noFolder: t("No folder allowed", "Kein Ordner erlaubt"),
    automatic: t(AUTOMATIC_LABEL, "Automatisch"),
    diagnosis: t("Diagnosis", "Diagnose"),
    change: t("Change", "Änderung"),
    unavailableHere: t("unavailable in this Workspace", "in diesem Arbeitsbereich nicht verfügbar"),
    workflowUnavailable: t(
      "The selected workflow is not available in this Workspace. Choose another one.",
      "Der ausgewählte Workflow ist in diesem Arbeitsbereich nicht verfügbar. Bitte einen anderen wählen.",
    ),
    deviceUnlisted: t(
      "This chat's saved run location is not one of your devices. Choose where to run.",
      "Der gespeicherte Ausführungsort dieses Chats gehört nicht zu den eigenen Geräten. Bitte einen Ausführungsort wählen.",
    ),
    workflowForNext: (label: string) => t(`Workflow for the next message: ${label}`, `Workflow für die nächste Nachricht: ${label}`),
    stepCount: (count: number) => t(`${count} steps`, `${count} ${count === 1 ? "Schritt" : "Schritte"}`),
  };
}

export function thinkingText(level: string, locale: Locale): string {
  return text(locale, thinkingLevelLabel(level), (THINKING_DE[level as ThinkingLevel] ?? THINKING_DE.light).label);
}

export function thinkingTitle(level: ThinkingLevel, locale: Locale): string {
  return text(locale, THINKING_SWITCH_TITLES[level], THINKING_DE[level].title);
}

export function workflowClassText(value: string, locale: Locale): string {
  const english = workflowClassLabel(value);
  return english ? text(locale, english, CLASS_LABELS_DE[value] ?? english) : "";
}

export function workflowStepsLine(option: WorkflowOption | undefined, locale: Locale): string {
  return workflowStepsText(option).replace(/^Steps:/, text(locale, "Steps:", "Schritte:"));
}

export function workflowTitleText(option: WorkflowOption, options: WorkflowOption[], locale: Locale): string {
  // Only the platform's own entry is translated; a workflow someone named stays as named.
  return option.selection === "no_workflow" && option.title === PLATFORM_NO_WORKFLOW_TITLE
    ? text(locale, PLATFORM_NO_WORKFLOW_TITLE, "Kein Workflow")
    : workflowOptionTitle(option, options);
}

// The host hands over the finished English label. It is translated only when it is exactly what the platform says for
// this chat's proposal; any other label is shown unchanged.
export function workflowPillText(label: string, proposal: WorkflowProposalView | null | undefined, locale: Locale): string {
  if (!label || label === AUTOMATIC_LABEL) return choiceCopy(locale).automatic;
  const chip = automaticWorkflowChip({ proposal });
  if (!proposal || chip.state !== "suggested" || label !== workflowChipText(chip)) return label;
  const title = proposal.workflowTitle || proposal.workflowKey;
  return text(locale, label, proposal.phased
    ? `${title} · wartet auf Start`
    : `Vorgeschlagen: ${title}${proposal.reason ? `: ${proposal.reason}` : ""}`);
}
