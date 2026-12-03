// The places a Workspace's flows may post to. A channel is bound from inside Teams, never typed in here: whoever writes
// "@Octryx post briefs here" in it owns it, and a flow that posts only to their own channel is theirs to publish.
import { useState } from "react";

import { readJson } from "../../chatApiClient";
import { postTargetPath, type PostTarget } from "./workFlowsModel";

export const BIND_HINT = "To add one, write “@Octryx post briefs here” in the Teams channel.";

export function WorkFlowTargets({ targets, onChanged }: { targets: PostTarget[]; onChanged: () => void }) {
  const [problem, setProblem] = useState("");
  const remove = (target: PostTarget) => {
    setProblem("");
    readJson(postTargetPath(target.id), { method: "DELETE" }).then(onChanged)
      .catch((error) => setProblem(error?.message || "The channel was not removed."));
  };
  return (
    <section className="work-flows__targets" aria-label="Places to post" data-testid="work-flows-targets">
      <h2>Places to post</h2>
      {targets.length ? (
        <ul>
          {targets.map((target) => (
            <li key={target.id} data-testid="work-flows-target">
              <strong>{target.name}</strong>
              <span>{target.own ? "Yours" : "Bound by a teammate"} · up to {target.ceiling} data</span>
              {target.mayRemove ? <button type="button" className="work-area__button" onClick={() => remove(target)}>Remove</button> : null}
            </li>
          ))}
        </ul>
      ) : <p className="work-flows__hint">No channel takes briefs yet.</p>}
      <p className="work-flows__hint">{BIND_HINT}</p>
      {problem ? <p className="work-flows__problem" role="alert">{problem}</p> : null}
    </section>
  );
}
