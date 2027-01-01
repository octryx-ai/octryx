export type PlanGuidance = {
  title: (version: number) => string;
  message: string;
  action: string;
  startHint: (version: number) => string;
};
