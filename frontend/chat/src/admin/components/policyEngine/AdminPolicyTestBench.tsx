import { useCallback, useEffect, useState } from "react";

import { text as t, useLocale, type Locale } from "../../../i18n/index";
import { deleteTestCase, loadEntities, loadPickerEntities, loadTestCases, runTestBench, runTestCases, saveTestCase } from "./policyEngineApi";
import { benchRequest, readBenchResult, readEntities, readTestCases, resourceField } from "./policyEngineBench";
import { readTestReport, refusalText } from "../../../features/policyEngine/policyEngineVersions";
import type { BenchEntities, BenchForm, BenchResult, TestCase } from "./policyEngineBench";
import type { TestReport } from "../../../features/policyEngine/policyEngineVersions";
import { readPickerEntities } from "../../../features/policyEngine/policyCatalogModel";
import type { NamedConnection } from "../../../features/policyEngine/policyCatalogModel";
import { BenchAnswer, BenchCases, BenchQuestion } from "./AdminPolicyTestBenchParts";

const EMPTY: BenchForm = { workspaceId: "", userId: "", action: "use_seat", value: "", tool: "", params: "", connection: "" };
const sourcesOf = (locale: Locale) => [
  { id: "published", label: t(locale, "Published policies", "Veröffentlichte Richtlinien") },
  { id: "draft", label: t(locale, "Current draft", "Aktueller Entwurf") },
];

// The bench's catalog (entities, connections, saved cases), the question, the answer and the busy/message state.
function usePolicyBench() {
  const [entities, setEntities] = useState<BenchEntities | null>(null);
  const [connections, setConnections] = useState<NamedConnection[]>([]);
  const [cases, setCases] = useState<TestCase[]>([]);
  const [form, setForm] = useState<BenchForm>(EMPTY);
  const [source, setSource] = useState("published");
  const [result, setResult] = useState<BenchResult | null>(null);
  const [report, setReport] = useState<TestReport | null>(null);
  const [name, setName] = useState("");
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const load = useCallback(async () => {
    try {
      const [rawEntities, rawCases] = await Promise.all([loadEntities(), loadTestCases()]);
      const read = readEntities(rawEntities);
      setEntities(read);
      setCases(readTestCases(rawCases));
      setForm((current) => (current.workspaceId ? current : { ...current, workspaceId: read.workspaces[0]?.id ?? "" }));
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    }
  }, []);
  useEffect(() => {
    void load();
    void loadPickerEntities().then((raw) => setConnections(readPickerEntities(raw).namedConnections)).catch(() => setConnections([]));
  }, [load]);

  return {
    entities, connections, cases, form, setForm, source, setSource, result, setResult, report, setReport, name, setName,
    busy, setBusy, message, setMessage, load,
  };
}

type Bench = ReturnType<typeof usePolicyBench>;

// Ask the question, run a change and reload, or run every saved case; each is busy while it runs.
function benchActions(bench: Bench, request: ReturnType<typeof benchRequest>["request"]) {
  const { source, setResult, setReport, setBusy, setMessage, load } = bench;
  const withSource = (body: Record<string, unknown>) => (source === "draft" ? { ...body, source: "draft" } : body);
  const ask = async () => {
    if (!request) return;
    setBusy(true);
    setMessage(null);
    try {
      setResult(readBenchResult(await runTestBench(withSource(request))));
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    } finally {
      setBusy(false);
    }
  };
  const act = async (action: () => Promise<unknown>, done: string) => {
    setBusy(true);
    setMessage(null);
    try {
      await action();
      await load();
      setMessage({ ok: true, text: done });
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    } finally {
      setBusy(false);
    }
  };
  const runAll = async () => {
    setBusy(true);
    try {
      setReport(readTestReport(await runTestCases(source === "draft" ? { source: "draft" } : {})));
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    } finally {
      setBusy(false);
    }
  };
  return { ask, act, runAll };
}

// Policies → "Test bench": "May <principal> do <action> on <resource> in <Workspace>?" with real Workspaces,
// users, tools, connections and model aliases. The answer names the deciding policies and, next to it, what the
// existing check decides. A question can be saved as a test case with its expected answer; saved cases run on every
// draft save and block publishing when they fail.
export function AdminPolicyTestBench() {
  const locale = useLocale();
  const sources = sourcesOf(locale);
  const bench = usePolicyBench();
  const { entities, connections, cases, form, setForm, source, setSource, result, setResult, report, name, setName, busy, message } = bench;

  if (!entities) return message ? <p className="workspace-classification__message" role="alert">{message.text}</p> : <p className="admin-panel__hint" role="status">{t(locale, "Loading…", "Wird geladen…")}</p>;

  const set = (patch: Partial<BenchForm>) => { setForm({ ...form, ...patch }); setResult(null); };
  const built = benchRequest(form, locale);
  const field = resourceField(form.action);
  const { ask, act, runAll } = benchActions(bench, built.request);
  const denied = result?.decision === "deny";

  return (
    <div className="policies__pane" data-testid="policy-test-bench">
      <section className="admin-panel__card" aria-label={t(locale, "Test bench", "Prüfstand")}>
        <div className="admin-panel__section-header">
          <span>{t(locale, "Ask the policies", "Richtlinien befragen")}</span>
          <span className="work-badge work-badge--neutral">{t(locale, "Against: ", "Gegen: ")}{sources.find((item) => item.id === source)?.label}</span>
        </div>
        <p className="admin-panel__hint">{t(locale, "Ask Cedar about a real Workspace and user. Nothing is executed and nothing is recorded.",
          "Fragen Sie Cedar zu einem echten Workspace und Benutzer. Nichts wird ausgeführt und nichts wird aufgezeichnet.")}</p>
        <BenchQuestion sources={sources} source={source} setSource={setSource} field={field} form={form} set={set} entities={entities}
          connections={connections} />
        {built.problem ? <p className="admin-panel__hint" data-testid="bench-problem">{built.problem}</p> : null}
        <div className="policies__row">
          <button type="button" className="admin-panel__action-btn admin-panel__action-btn--primary" data-testid="bench-ask"
            disabled={busy || !built.request} onClick={() => void ask()}>{t(locale, "Ask", "Fragen")}</button>
          {result ? (
            <>
              <span className={`work-badge ${denied ? "work-badge--danger" : "work-badge--active"}`} data-testid="bench-decision">{denied ? t(locale, "Denied", "Verweigert") : t(locale, "Allowed", "Erlaubt")} — {result.principal} · {result.action} · {result.resource}</span>
              {result.legacy ? <span className="policies__summary" data-testid="bench-legacy">{t(locale, "existing check: ", "bestehende Prüfung: ")}{result.legacy.decision}{result.legacy.reason ? ` (${result.legacy.reason})` : ""}</span> : null}
            </>
          ) : null}
        </div>
        {result ? (
          <BenchAnswer result={result} name={name} setName={setName} busy={busy} canSave={Boolean(built.request)}
            onSave={() => void act(() => saveTestCase({ name: name.trim(), expected: result.decision, request: built.request }),
              t(locale, "Test case saved.", "Testfall gespeichert."))} />
        ) : null}
        {message ? <p className={message.ok ? "admin-panel__success" : "workspace-classification__message"} role={message.ok ? "status" : "alert"} data-testid="bench-message">{message.text}</p> : null}
      </section>
      <BenchCases cases={cases} report={report} busy={busy} onRunAll={() => void runAll()}
        onDelete={(item) => void act(() => deleteTestCase(item.id), t(locale, "Test case deleted.", "Testfall gelöscht."))} />
    </div>
  );
}
