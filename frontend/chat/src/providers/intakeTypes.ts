export type IntakeSelection = Record<string, string[] | string>;
export type IntakeChoices = Record<string, string[] | boolean | string | null>;

export type WorkIntakeRules = {
  label: string;
  initial: () => IntakeSelection;
  check: (what: IntakeSelection) => string | null;
  name: (what: IntakeSelection) => string;
  describe: (what: IntakeChoices, t: (en: string, de: string) => string) => string[];
  discover?: (what: IntakeSelection, found: { excluded_states?: string[] }) => IntakeSelection;
  canCount?: (what: IntakeSelection) => boolean;
};
