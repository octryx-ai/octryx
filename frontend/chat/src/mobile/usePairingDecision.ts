// The pairing the Mac's browser confirms: reads its state, keeps looking until the phone has scanned, and sends the
// person's decision.

import { useCallback, useEffect, useState } from "react";

type View = { state: string; match_number?: string; phone?: string };
export type ConfirmStep =
  | { kind: "loading" }
  | { kind: "signin" }
  | { kind: "view"; view: View }
  | { kind: "failed"; message: string };

export const MESSAGES: Record<string, string> = {
  mobile_pairing_not_found: "This pairing does not exist or is not yours.",
  mobile_pairing_expired:
    "This pairing expired. Run octryx mobile pair again on your Mac.",
  mobile_pairing_used: "This pairing was already decided.",
  mobile_confirm_in_browser:
    "Open this page in your browser where you are signed in to the platform.",
};

// No answer from the platform: what was decided is unknown, so the page stays and "Try again" reads the pairing's state.
const UNREACHED = 0;

type Answer = { status: number; body: Record<string, unknown> };

async function call(path: string, init?: RequestInit): Promise<Answer> {
  const response = await fetch(path, {
    credentials: "same-origin",
    ...init,
    headers: {
      Accept: "application/json",
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
    },
  }).catch(() => null);
  if (!response) return { status: UNREACHED, body: {} };
  const body = (await response.json().catch(() => ({}))) as Record<
    string,
    unknown
  >;
  return { status: response.status, body };
}

const pairingPath = (pairingId: string) => `/api/v1/mobile/pairings/${encodeURIComponent(pairingId)}`;

function answeredStep({ status, body }: Answer, problem: string): ConfirmStep {
  if (status !== 200) return { kind: "failed", message: MESSAGES[String(body.reason)] ?? problem };
  return { kind: "view", view: body as View };
}

export function usePairingDecision(pairingId: string) {
  const [step, setStep] = useState<ConfirmStep>({ kind: "loading" });
  const [busy, setBusy] = useState(false);
  const [unreached, setUnreached] = useState(false);

  const load = useCallback(async () => {
    const answer = await call(pairingPath(pairingId));
    setUnreached(answer.status === UNREACHED);
    if (answer.status === UNREACHED) return;
    if (answer.status === 401) return setStep({ kind: "signin" });
    setStep(answeredStep(answer, "The pairing could not be loaded."));
  }, [pairingId]);

  useEffect(() => {
    if (!pairingId) {
      setStep({ kind: "failed", message: MESSAGES.mobile_pairing_not_found });
      return;
    }
    void load();
  }, [pairingId, load]);

  // Until the phone has scanned, keep looking.
  const waiting = step.kind === "view" && step.view.state === "pending";
  useEffect(() => {
    if (!waiting) return;
    const timer = window.setInterval(() => void load(), 1500);
    return () => window.clearInterval(timer);
  }, [waiting, load]);

  const decide = async (approve: boolean) => {
    setBusy(true);
    const answer = await call(`${pairingPath(pairingId)}/confirm`, {
      method: "POST",
      body: JSON.stringify({ approve }),
    });
    setBusy(false);
    setUnreached(answer.status === UNREACHED);
    if (answer.status === UNREACHED) return;
    setStep(answeredStep(answer, "The decision did not go through."));
  };

  return { step, busy, unreached, load, decide };
}
