// Badges of the Agents & workflows area: capability class, enforcement and plain status, on `work-badge`.
import {
  CLASS_BADGES, ENFORCEMENT_BADGES, isCapabilityClass, sentenceCase, type BadgeKind, type Enforcement,
} from "./badgeLabels";

export function Badge({ kind = "neutral", children }: { kind?: BadgeKind; children: string }) {
  return <span className={`work-badge work-badge--${kind}`}>{sentenceCase(children)}</span>;
}

/** `label` is the class in the page's language; without it the badge is English. */
export function ClassBadge({ value, label }: { value: unknown; label?: string }) {
  if (!isCapabilityClass(value)) return <Badge>{label ?? "Unknown class"}</Badge>;
  const [english, kind] = CLASS_BADGES[value];
  return <Badge kind={kind}>{label ?? english}</Badge>;
}

export function EnforcedBadge({ value }: { value: Enforcement }) {
  const [label, kind] = ENFORCEMENT_BADGES[value] ?? ENFORCEMENT_BADGES.guidance;
  return <Badge kind={kind}>{label}</Badge>;
}

export function Chip({ children, tone }: { children: string; tone?: "secondary" | "danger" }) {
  return <span className={`admin-policy-chip${tone ? ` admin-policy-chip--${tone}` : ""}`}>{children}</span>;
}
