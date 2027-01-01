// The effective setup page's state: the chosen inputs (kept while a source is open), the picker options and the
// prepared setup. A setup is only shown for the selection it was prepared for.
import { useCallback, useEffect, useRef, useState } from "react";

import { readJson } from "../../../../features/format/adminPanelHelpers";
import { useRemembered } from "../rememberedState";
import {
  EFFECTIVE_SETUP_PATH, readEffectiveSetup, readSetupOptions, setupQueryString,
  type EffectiveSetup, type SetupOptions, type SetupQuery,
} from "./effectiveSetupModel";

const EMPTY_OPTIONS: SetupOptions = { projects: [], users: [], agents: [], workflows: [] };
const EMPTY_QUERY: SetupQuery = { projectId: "", userId: "", agentId: "", workflowKey: "" };

const errorText = (error: unknown) =>
  error instanceof Error && error.message ? error.message : "The effective setup could not be loaded.";

function useSetupOptions(projectId: string) {
  const [options, setOptions] = useRemembered<SetupOptions>("effectiveSetup.options", EMPTY_OPTIONS);
  const [optionsFailed, setOptionsFailed] = useState(false);
  const latest = useRef(0);
  const loadOptions = useCallback(async () => {
    latest.current += 1;
    const request = latest.current;
    const params = projectId ? `?project_id=${encodeURIComponent(projectId)}` : "";
    try {
      const next = readSetupOptions(await readJson<unknown>(`${EFFECTIVE_SETUP_PATH}/options${params}`));
      if (request !== latest.current) return;
      setOptions(next);
      setOptionsFailed(false);
    } catch {
      if (request !== latest.current) return;
      // Agents and workflows belong to a Workspace: the last ones may be another's, so only the rest stays.
      setOptions((current) => ({ ...current, agents: [], workflows: [] }));
      setOptionsFailed(true);
    }
  }, [projectId, setOptions]);
  useEffect(() => { void loadOptions(); }, [loadOptions]);
  return { options, optionsFailed, loadOptions };
}

export function useEffectiveSetup() {
  const [query, setQuery] = useRemembered<SetupQuery>("effectiveSetup.query", EMPTY_QUERY);
  const { options, optionsFailed, loadOptions } = useSetupOptions(query.projectId);
  const [result, setResult] = useState<{ query: SetupQuery; setup: EffectiveSetup } | null>(null);
  const [problem, setProblem] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const latest = useRef(0);

  const load = useCallback(async () => {
    latest.current += 1;
    const request = latest.current;
    setLoading(true);
    setProblem(null);
    try {
      const params = setupQueryString(query);
      const setup = readEffectiveSetup(await readJson<unknown>(params ? `${EFFECTIVE_SETUP_PATH}?${params}` : EFFECTIVE_SETUP_PATH));
      if (request === latest.current) setResult({ query, setup });
    } catch (error) {
      if (request === latest.current) setProblem(errorText(error));
    } finally {
      if (request === latest.current) setLoading(false);
    }
  }, [query]);

  useEffect(() => { void load(); }, [load]);

  const change = (patch: Partial<SetupQuery>) => setQuery((current) => ({ ...current, ...patch }));
  const setup = result?.query === query ? result.setup : null;
  return { query, options, optionsFailed, loadOptions, setup, problem, loading, load, change };
}
