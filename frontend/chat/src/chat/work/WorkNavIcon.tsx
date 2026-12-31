import type { WorkNavKey } from "./workTypes";

const PATHS: Record<WorkNavKey, string[]> = {
  runs: ["M5 4l10 6-10 6z"],
  epics: ["M10 3l7 4-7 4-7-4z", "M3 11l7 4 7-4", "M3 14l7 4 7-4"],
  flows: ["M10 3a7 7 0 1 0 0 14a7 7 0 1 0 0-14z", "M10 6v4l3 2"],
  board: ["M4 4h5v12H4z", "M11 4h5v5h-5z", "M11 11h5v5h-5z"],
  changePlans: ["M5 4h7l3 3v9H5z", "M11 4v4h4", "M7 12h6"],
  intake: ["M10 3v9", "M6 8l4 4 4-4", "M4 14v2h12v-2"],
  writeback: ["M10 17V8", "M6 12l4-4 4 4", "M4 4h12"],
};

export function WorkNavIcon({ navKey }: { navKey: WorkNavKey }) {
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      {PATHS[navKey].map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}
