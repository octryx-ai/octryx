// The sign-in page of a phone that holds no valid credential: pair it from the Mac, or type the code the pairing
// page shows.

import { useState } from "react";
import type { MobileError } from "./mobileSession";
import { formatClaimInput } from "./mobileDeviceChats";
import { OctryxMark } from "./OctryxMark";

type Claim = (claim: string) => Promise<void>;

function claimProblem({ code, status }: MobileError): string {
  if (code === "mobile_rate_limited") return "Too many attempts. Wait a minute.";
  return status
    ? "This code is not valid. Check it, or pair again from your Mac."
    : "The platform could not be reached. Is the VPN on?";
}

function ClaimForm({ onClaim }: { onClaim: Claim }) {
  const [code, setCode] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const submit = async () => {
    setBusy(true);
    setError("");
    try {
      await onClaim(code);
    } catch (reason) {
      setError(claimProblem(reason as MobileError));
    } finally {
      setBusy(false);
    }
  };
  return (
    <form
      className="m-code-form"
      onSubmit={(event) => {
        event.preventDefault();
        void submit();
      }}
    >
      <label htmlFor="m-claim">Code from the pairing page</label>
      <input
        id="m-claim"
        inputMode="text"
        autoCapitalize="characters"
        autoComplete="one-time-code"
        placeholder="XXXX-XXXX"
        value={code}
        aria-invalid={error ? true : undefined}
        aria-describedby={error ? "m-claim-error" : undefined}
        onChange={(event) => setCode(formatClaimInput(event.target.value))}
      />
      {error && (
        <p id="m-claim-error" className="m-error" role="alert">
          {error}
        </p>
      )}
      <button
        type="submit"
        className="m-primary m-full"
        disabled={code.length !== 9 || busy}
      >
        Sign in
      </button>
    </form>
  );
}

export function ConnectPage({ onClaim }: { onClaim: Claim }) {
  return (
    <main className="m-center">
      <OctryxMark size={56} />
      <h1 className="m-title">Connect to your Mac</h1>
      <ol className="m-steps">
        <li>
          On your Mac, choose <b>Connect iPhone…</b> in the Octryx menu, or run{" "}
          <code>octryx mobile pair</code>.
        </li>
        <li>
          Scan the QR code with the Camera and confirm the number on your Mac.
        </li>
      </ol>
      <ClaimForm onClaim={onClaim} />
    </main>
  );
}
