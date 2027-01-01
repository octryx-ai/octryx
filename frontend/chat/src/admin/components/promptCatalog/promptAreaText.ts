// Readable names and one-line explanations of the prompt areas ("evidence_guard"), and the German names of the
// server's sub-groups. The technical key stays visible next to the name; an unknown area shows only its key.
import { text as t, type Locale } from "../../../i18n/index";

type Words = [english: string, german: string];
type AreaWords = { name: Words; about: Words };

const AREAS: Record<string, AreaWords> = {
  analysis: {
    name: ["Request analysis", "Analyse der Anfrage"],
    about: ["How a request is analysed and which evidence is planned for it.", "Wie eine Anfrage analysiert und welche Belege dafür eingeplant werden."],
  },
  coding: {
    name: ["Coding", "Programmierung"],
    about: ["Texts for the coding agent, its test-first phases and the lessons of a session.", "Texte für den Coding-Agenten, seine Test-zuerst-Phasen und die Erkenntnisse einer Sitzung."],
  },
  context: {
    name: ["Conversation context", "Gesprächskontext"],
    about: ["How long conversations are summarised, shortened and resumed.", "Wie lange Gespräche zusammengefasst, gekürzt und fortgesetzt werden."],
  },
  evidence: {
    name: ["Evidence and citations", "Belege und Quellenangaben"],
    about: ["Rules for grounding an answer in sources and citing them.", "Regeln, wie Antworten auf Quellen gestützt und diese angegeben werden."],
  },
  evidence_guard: {
    name: ["Missing sources", "Fehlende Quellen"],
    about: ["What the agent is told when an answer lacks sources: the reminder and the refusal.", "Was der Agent erhält, wenn einer Antwort Quellen fehlen: Erinnerung und Ablehnung."],
  },
  guard: {
    name: ["Step control", "Schrittkontrolle"],
    about: ["What each step must deliver, and how a stuck agent gets out of a loop.", "Was jeder Schritt liefern muss und wie ein festgefahrener Agent aus einer Schleife findet."],
  },
  judge: {
    name: ["Checks by a model", "Prüfungen durch ein Modell"],
    about: ["Texts for the model that evaluates conditions, commands and reviews.", "Texte für das Modell, das Bedingungen, Befehle und Reviews bewertet."],
  },
  knowledge: {
    name: ["Knowledge", "Wissen"],
    about: ["Texts for the model that works on the Workspace knowledge.", "Texte für das Modell, das das Wissen der Workspaces verarbeitet."],
  },
  loop: {
    name: ["Turn reminders", "Hinweise während der Antwort"],
    about: ["Reminders and stop texts the agent gets while it is answering.", "Erinnerungen und Stopptexte, die der Agent während der Antwort erhält."],
  },
  office: {
    name: ["Office documents", "Office-Dokumente"],
    about: ["Corporate identity and actions for Word, Excel and PowerPoint files.", "Erscheinungsbild und Aktionen für Word-, Excel- und PowerPoint-Dateien."],
  },
  personality: {
    name: ["Communication style", "Kommunikationsstil"],
    about: ["How a person's communication preferences are passed to the agent.", "Wie die Kommunikationsvorlieben einer Person an den Agenten übergeben werden."],
  },
  run: {
    name: ["Workflow runs", "Workflow-Läufe"],
    about: ["What a run sends its agent between the phases of a workflow.", "Was ein Lauf seinem Agenten zwischen den Phasen eines Workflows sendet."],
  },
  secure_work: {
    name: ["Secure delivery", "Sichere Lieferung"],
    about: ["Work plan, CI/CD, review and the gate before delivery.", "Arbeitsplan, CI/CD, Review und die Freigabe vor der Lieferung."],
  },
  tool_guard: {
    name: ["Tool results", "Tool-Ergebnisse"],
    about: ["How tool results are summarised and what the agent should do with them.", "Wie Tool-Ergebnisse zusammengefasst werden und was der Agent damit tun soll."],
  },
  workflow: {
    name: ["Workflow selection", "Workflow-Auswahl"],
    about: ["Rules for the workflow catalog and for proposing a workflow.", "Regeln für den Workflow-Katalog und für Workflow-Vorschläge."],
  },
};

export function promptAreaText(area: string, locale: Locale): { name: string; about: string } | null {
  const words = Object.hasOwn(AREAS, area) ? AREAS[area] : null;
  return words ? { name: t(locale, ...words.name), about: t(locale, ...words.about) } : null;
}

const GERMAN_SUB_GROUPS: Record<string, string> = {
  "Pipeline and launcher": "Pipeline und Launcher",
  Evidence: "Belege",
  "Team and coordinator": "Team und Koordination",
  "Light path": "Kurzer Ablauf",
  Models: "Modelle",
  "Blocks and pauses": "Sperren und Pausen",
  "Phase brief": "Phasenauftrag",
  Continuation: "Fortsetzung",
  Other: "Weitere",
};

// The server names the sub-groups in English; a new one without a translation keeps its name.
export function subGroupText(label: string, locale: Locale): string {
  return t(locale, label, GERMAN_SUB_GROUPS[label] ?? label);
}
