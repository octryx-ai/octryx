import type { VerificationEvidence, VerificationItem, VerificationReason } from "./verificationApi";

const ORDER: Record<VerificationReason, number> = { changed: 0, expired: 0, current: 1, retired: 2 };
const DAY_MS = 24 * 60 * 60 * 1000;

/** Adds a page to the known cases: one row per case, the newest answer wins, due cases first in server order. */
export function mergeVerifications(known: VerificationItem[], page: VerificationItem[]): VerificationItem[] {
  const byId = new Map(known.map((item) => [item.id, item]));
  page.forEach((item) => byId.set(item.id, item));
  return Array.from(byId.values()).sort((a, b) => ORDER[a.reason] - ORDER[b.reason]);
}

const pad = (value: number) => String(value).padStart(2, "0");

/** The first day that is in the future both for this browser and in UTC, as YYYY-MM-DD. */
export function earliestValidUntil(now: Date): string {
  const local = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`;
  const utc = now.toISOString().slice(0, 10);
  const today = local > utc ? local : utc;
  return new Date(Date.parse(`${today}T00:00:00Z`) + DAY_MS).toISOString().slice(0, 10);
}

/** A real calendar day, written YYYY-MM-DD, that lies in the future. */
export function isFutureDay(value: string, now: Date): boolean {
  if (!/^\d{4}-\d{2}-\d{2}$/.test(value)) return false;
  const time = Date.parse(`${value}T00:00:00Z`);
  return Number.isFinite(time) && new Date(time).toISOString().slice(0, 10) === value && value >= earliestValidUntil(now);
}

/** The evidence belongs to another version than the listed case, so neither may be acted on. */
export function isOutdated(item: VerificationItem, evidence: VerificationEvidence | null): boolean {
  return evidence !== null && evidence.version !== item.version;
}

/** Only a current passage that was loaded for exactly this version can be confirmed. */
export function mayVerify(item: VerificationItem, evidence: VerificationEvidence | null): boolean {
  return item.reason !== "retired" && Boolean(item.current_key) && evidence !== null && !isOutdated(item, evidence)
    && Boolean(evidence.current_key) && Boolean(evidence.current?.trim());
}

export function mayCheck(item: VerificationItem): boolean {
  return item.reason === "current" && Boolean(item.current_key);
}
