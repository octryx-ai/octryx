// The colour keys a classification level may carry (stored with the level); unknown keys show the custom colour.
export const LEVEL_COLORS = ["custom", "public", "internal", "confidential", "restricted", "secret"] as const;
export type LevelColor = (typeof LEVEL_COLORS)[number];

export function levelColorClass(color: string | null | undefined): string {
  return `sk-c-${(LEVEL_COLORS as readonly string[]).includes(color ?? "") ? color : "custom"}`;
}
