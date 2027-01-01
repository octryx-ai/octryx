// The incident analysis as the Work Item shows it, shared by the model that reads it and its texts.
import type { ReporterQuestion } from "../../../features/securityControls/securityControlsModel";

export type AnalysisState = "none" | "running" | "done" | "failed" | "needs_configuration" | "denied" | "skipped";

export type Citation = { label: string; url: string | null; verified: boolean | null };
export type EvidenceLine = { text: string; citation: Citation | null };
export type SimilarTicket = { number: string; title: string; url: string | null; verified: boolean | null };

export type IncidentAnalysis = {
  summary: string;
  impact: string;
  likelyCause: string;
  confidence: string;
  affectedComponents: string[];
  evidence: EvidenceLine[];
  similarTickets: SimilarTicket[];
  nextSteps: string[];
  openQuestions: string[];
};

export type AnalysisView = {
  id: string | null;
  state: AnalysisState;
  reason: string | null;
  detail: string | null;
  runner: "governed" | "seat" | null;
  model: string | null;
  command: string | null;
  startedAt: string | null;
  finishedAt: string | null;
  analysis: IncidentAnalysis | null;
  reused: boolean;
  reporterQuestion: ReporterQuestion | null;
};
