import { PLAN_STATUS } from "../work/planStatus";
import type { PlanGuidance } from "./planGuidance";

// German for the Coding-to-Work handoff, case by case as codingWorkActionModel words it in English.

const needsApproval = (version: number) =>
  `Der Agent braucht einen freigegebenen Plan; er startet erst, wenn Plan v${version} oder eine neuere Version freigegeben ist.`;

export const PLAN_GUIDANCE_GERMAN: Record<string, PlanGuidance> = {
  [PLAN_STATUS.needsClarification]: {
    title: (version) => `Plan v${version} hat offene Fragen`,
    message:
      "Sehen Sie sich die offenen Fragen unter Arbeit an: Sie nennen fehlenden Kontext. Sobald Aufgabe, Repository oder " +
      "Prüfer korrigiert sind, erstellen Sie dort eine neue Planversion; danach entscheidet ein Prüfer.",
    action: "Offene Fragen ansehen",
    startHint: needsApproval,
  },
  [PLAN_STATUS.readyForReview]: {
    title: (version) => `Plan v${version} wartet auf eine Prüfentscheidung`,
    message: "Ein Prüfer gibt den Plan unter Arbeit frei, bittet um Klärung oder lehnt ihn ab.",
    action: "Plan prüfen",
    startHint: needsApproval,
  },
  [PLAN_STATUS.rejected]: {
    title: (version) => `Plan v${version} wurde abgelehnt`,
    message:
      "Ein abgelehnter Plan kann nicht freigegeben werden. Sehen Sie ihn unter Arbeit an und erstellen Sie dort eine neue " +
      "Planversion, sobald der fehlende Kontext ergänzt ist.",
    action: "Abgelehnten Plan öffnen",
    startHint: () => "Der Agent kann erst starten, wenn eine neue Planversion erstellt und freigegeben ist.",
  },
  [PLAN_STATUS.draft]: {
    title: (version) => `Plan v${version} ist ein Entwurf`,
    message: "Prüfen Sie den Plan unter Arbeit: Ein Prüfer kann dort entscheiden, oder Sie erstellen eine neue Version.",
    action: "Planentwurf öffnen",
    startHint: needsApproval,
  },
};

export const ANSWER_GUIDANCE_GERMAN = {
  message: (version: number) =>
    `Beantworten Sie die offenen Fragen zu Plan v${version} unter Arbeit und erzeugen Sie dann v${version + 1} aus den ` +
    "Antworten. Unbeantwortete Fragen bleiben in der neuen Version offen; danach entscheidet ein Prüfer. Antworten ändern " +
    "weder Repository- noch Prüfer-Einrichtung: Korrigieren Sie diese zuerst unter Arbeit, wenn eine Frage davon abhängt.",
  action: "Offene Fragen beantworten",
};

export const CHECKING_GERMAN = {
  title: "Offene Aufgaben unter Arbeit werden geprüft",
  message: "Plan und Hindernisse dieser Sitzung werden geladen.",
};

export const MISSING_PLAN_GERMAN = {
  title: "Noch kein Änderungsplan",
  message:
    "Coding braucht einen freigegebenen Änderungsplan. Öffnen Sie den Vorgang und erstellen Sie dort im Abschnitt " +
    "Änderungsplan einen Plan, sobald betroffene Repositorys und Prüfer feststehen.",
  startHint: "Der Agent braucht einen freigegebenen Änderungsplan; dieser Vorgang hat noch keinen.",
};

export function outdatedPlanGerman(version: number) {
  return {
    title: `Plan v${version} ist freigegeben, aber veraltet`,
    message:
      "Die Quellaufgabe wurde nach der Freigabe geändert, daher ist eine neue Planversion nötig. Erstellen Sie sie unter " +
      "Arbeit aus dem Plan; danach gibt ein Prüfer sie frei.",
    startHint: `Der Agent kann erst starten, wenn eine neue Planversion v${version} ersetzt und freigegeben ist.`,
  };
}

export const openPlanGerman = (version: number) => `Plan v${version} öffnen`;

export function blockedGerman(version: number, { approved, humanReview, listed }: {
  approved: boolean; humanReview: boolean; listed: boolean;
}) {
  const note = approved
    ? `Plan v${version} ist bereits freigegeben; eine weitere Freigabe oder neue Version behebt diese Hindernisse nicht.`
    : `Plan v${version} löst diese Hindernisse nicht.`;
  const next = listed
    ? "Sehen Sie sie am Vorgang oder im Aufgaben-Chat an."
    : "Es sind keine Einzelheiten zu Hindernissen erfasst; sehen Sie sich den Vorgang an.";
  return {
    title: humanReview ? "Quellnachweise müssen von einem Menschen geprüft werden" : "Coding ist blockiert",
    message: `${note} ${next}`,
    startHint: "Der Agent kann nicht starten, solange diese Sitzung Arbeit erfordert.",
  };
}
