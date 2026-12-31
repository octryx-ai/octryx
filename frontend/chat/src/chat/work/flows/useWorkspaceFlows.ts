// What the Flows page loads for one Workspace. An answer that arrives after the Workspace changed is dropped, and a
// failed load is reported as such: it never reads as "no flow" or "no source connected".
import { useCallback, useEffect, useRef, useState } from "react";

import { readJson } from "../../../features/api/chatApiClient";
import { failure, message, type Message } from "./flowText";
import {
  flowsPath, postTargetsPath, readFlows, readMayAuthor, readPostTargets, readSources, settingsPath, sourcesPath,
  type Flow, type FlowSources, type PostTarget,
} from "./workFlowsModel";

const NO_SOURCES: FlowSources = { sources: [], mayConnect: false };
const NOT_LOADED = message("The flows could not be loaded.", "Die Flows konnten nicht geladen werden.");

export function useWorkspaceFlows(workspaceId: string, reloadKey?: string | number) {
  const [flows, setFlows] = useState<Flow[] | null>(null);
  const [sources, setSources] = useState<FlowSources>(NO_SOURCES);
  const [sourcesReady, setSourcesReady] = useState(false);
  const [sourcesFailed, setSourcesFailed] = useState(false);
  const [targets, setTargets] = useState<PostTarget[]>([]);
  const [problem, setProblem] = useState<Message | null>(null);
  // Only an explicit "no" hides the form; the server still refuses a person who may not author.
  const [mayAuthor, setMayAuthor] = useState(true);
  const latest = useRef(0);
  const shownWorkspace = useRef(workspaceId);
  shownWorkspace.current = workspaceId;

  const load = useCallback(() => {
    // An action that ends after the switch still holds the last Workspace's `load`.
    if (shownWorkspace.current !== workspaceId) return;
    latest.current += 1;
    const request = latest.current;
    const get = (path: string, use: (payload: unknown) => void, failed: (error: Error) => void) => {
      readJson(path).then(
        (payload) => { if (request === latest.current) use(payload); },
        (error) => { if (request === latest.current) failed(error); },
      );
    };
    get(flowsPath(workspaceId), (payload) => { setFlows(readFlows(payload)); setProblem(null); },
      (error) => setProblem(failure(error, NOT_LOADED)));
    get(sourcesPath(workspaceId), (payload) => { setSources(readSources(payload)); setSourcesReady(true); setSourcesFailed(false); },
      () => setSourcesFailed(true));
    get(postTargetsPath(workspaceId), (payload) => setTargets(readPostTargets(payload)), () => setTargets([]));
    get(settingsPath(workspaceId), (payload) => setMayAuthor(readMayAuthor(payload)), () => setMayAuthor(true));
  }, [workspaceId]);

  // Nothing of the last Workspace stays on screen while this one loads.
  useEffect(() => {
    setFlows(null);
    setSources(NO_SOURCES);
    setSourcesReady(false);
    setSourcesFailed(false);
    setTargets([]);
    setProblem(null);
  }, [workspaceId]);
  useEffect(() => { load(); }, [load, reloadKey]);

  return { flows, sources, sourcesReady, sourcesFailed, targets, problem, mayAuthor, load };
}
