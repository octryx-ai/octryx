import type { WorkIntakeRules } from "./intakeTypes";
import type { ReactNode } from "react";

export type ProviderBrand = {
  key: string;
  icon: ReactNode;
  color: string;
  /** Shown on automation cards only; connector tiles keep the neutral monogram. */
  automationOnly?: boolean;
};

export type AccountPlatform = {
  platform: string;
  verifiable?: boolean;
  findByEmail?: boolean;
  description: string;
  german: string;
};

export type ProviderFacts = {
  presentation?: import("./presentationTypes").Presentation;
  intake?: WorkIntakeRules;
  identity?: { unknownAccount: string; cloud: string; triage: string };
  issue?: { project: string; url: string; label: string; projects: string; ticketTool: RegExp; httpError: RegExp };
  incidents?: { autoAnalyze: string; alreadyPosted: string };
  searchProgress?: string;
  genericGlyph?: boolean;
  worknoteReasons?: Record<string, readonly [string, string]>;
  analysisLabelError?: readonly [string, string];
  writeback?: {
    label: { en: string; de: string };
    adminDe: string;
    purpose: { en: string; de: string };
    choose: { en: string; de: string };
    keywords: { en: string[]; de: string[] };
  };
  key: string;
  accounts?: AccountPlatform[];
  /** A polled webhook source and the label of its query field. */
  polledSource?: { source: string; queryLabel: string };
  /** A code host whose webhooks carry no timestamp header, and its place in the list of names. */
  untimestampedHost?: { name: string; position: number };
};
