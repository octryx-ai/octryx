export type PayloadView = {
  heading: string;
  lines: string[];
  blockers: string[];
  missing: string | null;
  text: string | null;
  testAlert: string | null;
  // A flow's brief: Markdown the card renders, never shown as one raw line.
  markdown?: string | null;
};
