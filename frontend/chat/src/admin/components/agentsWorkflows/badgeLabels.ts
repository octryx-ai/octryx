// Labels and tones of the Agents & workflows badges; awBadges renders them.
export type BadgeKind = "active" | "running" | "attention" | "danger" | "neutral";

export type CapabilityClass = "read_only" | "change" | "deliver";

export type Enforcement = "enforced" | "guided" | "guidance";

export const CLASS_BADGES: Record<CapabilityClass, [string, BadgeKind]> = {
  read_only: ["Read-only", "neutral"],
  change: ["Change", "attention"],
  deliver: ["Deliver", "danger"],
};

export const ENFORCEMENT_BADGES: Record<Enforcement, [string, BadgeKind]> = {
  enforced: ["Enforced", "active"],
  guided: ["Guided", "running"],
  guidance: ["Guidance only", "neutral"],
};

export function isCapabilityClass(value: unknown): value is CapabilityClass {
  return value === "read_only" || value === "change" || value === "deliver";
}

/** A label in sentence case ("built-in" → "Built-in", "✓ ok" → "✓ Ok"); one that starts with a number is kept. */
export function sentenceCase(text: string): string {
  return text.replace(/^([^A-Za-z0-9]*)([a-z])/, (_match, lead: string, letter: string) => lead + letter.toUpperCase());
}

export function classLabel(value: unknown): string {
  return isCapabilityClass(value) ? CLASS_BADGES[value][0] : "Unknown class";
}
