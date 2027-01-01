import type { CoverageRow } from "./contentSecurityModel";

export const GAP_TONE = "none";

export const rowHasGap = (row: CoverageRow) => row.cells.some((cell) => cell.tone === GAP_TONE);
