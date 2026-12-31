// /m/confirm?p=<pairing>: opened on the Mac by `octryx-claude mobile pair` in the person's browser, where they are
// signed in to the platform. Only this web session confirms a phone (never the Mac's gateway token): it shows the
// phone and its two-digit number and connects or declines.

import { LoadProblem } from "./LoadProblem";
import { OctryxMark } from "./OctryxMark";
import { MESSAGES, usePairingDecision, type ConfirmStep } from "./usePairingDecision";

type Decide = (approve: boolean) => Promise<void>;
type PairingView = Extract<ConfirmStep, { kind: "view" }>["view"];

function ScannedPhone({ view, busy, decide }: { view: PairingView; busy: boolean; decide: Decide }) {
  return (
    <section className="m-card m-step">
      <span className="m-eyebrow">
        {view.phone ?? "A phone"} shows
      </span>
      <strong className="m-number">{view.match_number}</strong>
      <p className="m-muted">
        Connect only if your phone shows the same number.
      </p>
      <div className="m-buttons m-confirm-buttons">
        <button
          type="button"
          className="m-primary"
          disabled={busy}
          onClick={() => void decide(true)}
        >
          Connect
        </button>
        <button
          type="button"
          disabled={busy}
          onClick={() => void decide(false)}
        >
          Decline
        </button>
      </div>
    </section>
  );
}

function PairingState({ view, busy, decide }: { view: PairingView; busy: boolean; decide: Decide }) {
  return (
    <>
      {view.state === "pending" && (
        <p className="m-muted">Scan the QR code with your phone.</p>
      )}
      {view.state === "scanned" && <ScannedPhone view={view} busy={busy} decide={decide} />}
      {["confirmed", "claimed"].includes(view.state) && (
        <p>
          Connected. On your iPhone: Share → Add to Home Screen, then open
          Octryx.
        </p>
      )}
      {view.state === "denied" && (
        <p>Declined. The phone was not connected.</p>
      )}
      {view.state === "expired" && (
        <p className="m-error">{MESSAGES.mobile_pairing_expired}</p>
      )}
    </>
  );
}

export function ConfirmPage() {
  const pairingId = new URLSearchParams(window.location.search).get("p") ?? "";
  const { step, busy, unreached, load, decide } = usePairingDecision(pairingId);
  const next = encodeURIComponent(`/m/confirm?p=${pairingId}`);
  return (
    <main className="m-center">
      <OctryxMark size={56} />
      <h1 className="m-title">Connect a phone</h1>
      {unreached && <LoadProblem text="The platform could not be reached. Check the connection." onRetry={load} />}
      {step.kind === "loading" && !unreached && <p className="m-muted">Loading…</p>}
      {step.kind === "signin" && (
        <p>
          <a className="m-link" href={`/chat/login?next=${next}`}>
            Sign in to the platform
          </a>{" "}
          to confirm the phone.
        </p>
      )}
      {step.kind === "failed" && (
        <p className="m-error" role="alert">
          {step.message}
        </p>
      )}
      {step.kind === "view" && <PairingState view={step.view} busy={busy} decide={decide} />}
    </main>
  );
}
