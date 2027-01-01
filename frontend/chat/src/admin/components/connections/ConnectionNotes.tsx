// What an admin must know before changing a connection: why it fails and whom that affects, and that a change reaches
// the whole platform.
import { TimeText } from "../../../features/format/TimeText";
import { StatusLabel } from "../../../layout/StatusLabel";
import type { AvailableIn, ConnectionDetail, TestResult } from "./connectionsModel";

type FailingConnection = Pick<ConnectionDetail, "state" | "stateReason" | "lastTestedAt" | "availableIn" | "workspaces">;

/** Cause, affected Workspaces and last test of a failing connection; a test run just now replaces the stored result. */
export function ConnectionFailure({ detail, testResult }: { detail: FailingConnection; testResult: TestResult | null }) {
  if ((testResult?.state ?? detail.state) !== "failing") return null;
  const cause = testResult
    ? testResult.stateReason || testResult.checks.find((check) => !check.ok && check.message)?.message
    : detail.stateReason;
  const affected = detail.availableIn === "all" ? "All Workspaces" : detail.workspaces.map((ref) => ref.name).join(", ") || "No Workspace";
  return (
    <section className="connect-note connect-note--problem" aria-label="Why this connection fails" data-testid="connection-failure">
      <StatusLabel label="Failing" tone="problem" />
      <dl className="connect-facts">
        <dt>Cause</dt><dd>{cause || "The last test gave no reason. Test it again to see one."}</dd>
        <dt>Affected</dt><dd>{affected}</dd>
        <dt>Last test</dt><dd><TimeText value={testResult ? testResult.testedAt : detail.lastTestedAt} mode="recent" fallback="Never" /></dd>
      </dl>
    </section>
  );
}

export function PlatformScopeNote({ availableIn }: { availableIn: AvailableIn }) {
  if (availableIn !== "all") return null;
  return (
    <p className="connect-note" role="note" data-testid="connection-platform-scope">
      Platform-wide: every Workspace can use this connection, so a change here affects all of them.
    </p>
  );
}
