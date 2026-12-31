import type { CodingNavKey } from "./codingNav";

export type { CodingNavKey };

export function CodingNavIcon({ navKey }: { navKey: CodingNavKey | "knowledge" }) {
  const paths: Record<CodingNavKey | "knowledge", string[]> = {
    knowledge: ["M10 5Q6 2 2 4V16Q6 14 10 17Q14 14 18 16V4Q14 2 10 5V17"],
    sessions: ["M5 4h10v12H5z", "M7 7h6", "M7 10h4"],
    map: ["M3 3h5v5H3zM12 12h5v5h-5zM3 12h5v5H3zM5.5 8v4M8 5.5h6.5V12"],
    repositories: ["M5 3h8l2 2v12H5z", "M8 8l-2 2 2 2", "M12 8l2 2-2 2"],
    pipelines: ["M4 5h4v4H4z", "M12 5h4v4h-4z", "M4 13h4v4H4z", "M8 7h4", "M8 15h4", "M14 9v4"],
    rules: ["M10 3l6 2.5v4.5c0 3.4-2.5 6.2-6 7-3.5-.8-6-3.6-6-7V5.5z", "M7.5 10l1.8 1.8L13 8"],
  };
  return (
    <svg viewBox="0 0 20 20" aria-hidden="true">
      {paths[navKey].map((path) => (
        <path key={path} d={path} />
      ))}
    </svg>
  );
}
