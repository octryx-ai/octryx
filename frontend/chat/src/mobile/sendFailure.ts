// A missing reply does not prove that delivery failed.

import type { MobileError } from "./mobileSession";

const UNCONFIRMED = "No answer arrived. It may have gone through: check before you try again.";

export function sendFailure(reason: unknown, fallback: string): string {
  const { status, code } = (reason ?? {}) as Partial<MobileError>;
  if (code) return code.replace(/_/g, " ");
  return !status || status >= 500 ? UNCONFIRMED : fallback;
}
