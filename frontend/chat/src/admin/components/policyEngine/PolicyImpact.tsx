import { useCallback, useEffect, useState } from "react";

import { generateExamples, saveTestCase } from "./policyEngineApi";
import { refusalText } from "../../../features/policyEngine/policyEngineVersions";
import { exampleCase, readImpact } from "./policyLifecycleModel";
import type { Impact } from "./policyLifecycleModel";
import { getLocale, text as t, useLocale } from "../../../i18n/index";
import { PolicyRef } from "./PolicyRef";
import { PolicyTestReport } from "./PolicyTestReport";
import "./policyDrawers.css";

// "What would this block?": generated questions the policy must block and one it must
// leave alone, answered by the test bench against the draft with this policy, and the saved test cases against the
// same candidate. Each example can be saved as a test case that records the intent (block → deny, control → allow).
export function PolicyImpact({ model, originalId, policyName, auto = true, onOpenBench }: {
  model: unknown;
  originalId: string | null;
  policyName: string;
  auto?: boolean;
  onOpenBench?: () => void;
}) {
  const locale = useLocale();
  const [impact, setImpact] = useState<Impact | null>(null);
  const [busy, setBusy] = useState(false);
  const [message, setMessage] = useState<{ ok: boolean; text: string } | null>(null);

  const run = useCallback(async () => {
    setBusy(true);
    setMessage(null);
    try {
      setImpact(readImpact(await generateExamples(model, originalId)));
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    } finally {
      setBusy(false);
    }
  }, [model, originalId]);

  useEffect(() => { if (auto) void run(); }, [auto, run]);

  const save = async (indexes: number[]) => {
    if (!impact) return;
    setBusy(true);
    try {
      for (const index of indexes) await saveTestCase(exampleCase(impact.examples[index], policyName));
      setMessage({ ok: true, text: indexes.length === 1 ? t(getLocale(), "Saved as a test case.", "Als Testfall gespeichert.")
        : t(getLocale(), `${indexes.length} examples saved as test cases.`, `${indexes.length} Beispiele als Testfälle gespeichert.`) });
    } catch (error) {
      setMessage({ ok: false, text: refusalText(error) });
    } finally {
      setBusy(false);
    }
  };
  const savable = impact ? impact.examples.map((item, index) => (item.answer.error ? -1 : index)).filter((index) => index >= 0) : [];

  return (
    <div className="policies__pane" data-testid="policy-impact">
      <div className="admin-panel__section-header">
        <span>{t(locale, "What would this block?", "Was würde sie sperren?")}</span>
        <span className="work-badge work-badge--neutral">{t(locale, "Test bench", "Prüfstand")}{impact?.policySource ? ` · ${impact.policySource}` : ""}</span>
      </div>
      {!impact ? (
        <div className="policies__row">
          <button type="button" className="admin-panel__action-btn" data-testid="policy-impact-run" disabled={busy} onClick={() => void run()}>{busy ? t(locale, "Asking…", "Wird geprüft…") : t(locale, "Run examples", "Beispiele ausführen")}</button>
        </div>
      ) : (
        <ImpactResults impact={impact} busy={busy} savable={savable} save={save} run={run} onOpenBench={onOpenBench} />
      )}
      {message ? <p className={message.ok ? "admin-panel__success" : "workspace-classification__message"} role={message.ok ? "status" : "alert"} data-testid="policy-impact-message">{message.text}</p> : null}
    </div>
  );
}

// The answers: one row per example (blocked, allowed or an error, and whether as intended), the saves and the saved
// test cases run against the same candidate.
function ImpactResults({ impact, busy, savable, save, run, onOpenBench }: {
  impact: Impact;
  busy: boolean;
  savable: number[];
  save: (indexes: number[]) => Promise<void>;
  run: () => Promise<void>;
  onOpenBench?: () => void;
}) {
  const locale = useLocale();
  return (
    <>
      {impact.workspaceName ? <p className="admin-panel__hint">{t(locale, "Asked for the Workspace ", "Geprüft für den Workspace ")}<b>{impact.workspaceName}</b>.</p> : null}
      {impact.notes.map((note) => <div key={note} className="policies__warn" data-testid="policy-impact-note">{note}</div>)}
      <div data-testid="policy-impact-examples">
        {impact.examples.map((example, index) => {
          const blocked = example.answer.decision === "deny";
          return (
            <div key={`${example.name}-${index}`} className="policies__impact-row" data-testid="policy-impact-example">
              <span className={`work-badge ${example.answer.error ? "work-badge--attention" : blocked ? "work-badge--danger" : "work-badge--active"}`}>
                {example.answer.error ? t(locale, "Error", "Fehler") : blocked ? t(locale, "Blocked", "Gesperrt") : t(locale, "Allowed", "Erlaubt")}
              </span>
              <span>
                {example.name}{example.kind === "control" ? t(locale, " — control", " – Kontrolle") : ""}
                {example.answer.determining.length ? <>{t(locale, " · by ", " · durch ")}{example.answer.determining.map((id, at) => <span key={id}>{at ? ", " : ""}<PolicyRef id={id} className="policies__ref" /></span>)}</> : null}
                {!example.answer.asExpected ? <span className="policies__fail" data-testid="policy-impact-unexpected">{t(locale, " · not as intended: ", " · nicht wie beabsichtigt: ")}{example.kind === "block" ? t(locale, "this policy does not block it", "diese Richtlinie sperrt es nicht") : t(locale, "this policy blocks it", "diese Richtlinie sperrt es")}</span> : null}
                {" "}<button type="button" className="policies__link" data-testid="policy-impact-save" disabled={busy || Boolean(example.answer.error)} onClick={() => void save([index])}>{t(locale, "Save as test case", "Als Testfall speichern")}</button>
              </span>
            </div>
          );
        })}
      </div>
      <div className="policies__row">
        <button type="button" className="admin-panel__action-btn" data-testid="policy-impact-save-all" disabled={busy || !savable.length} onClick={() => void save(savable)}>{t(locale, "Save examples as test cases", "Beispiele als Testfälle speichern")}</button>
        {onOpenBench ? <button type="button" className="admin-panel__action-btn" onClick={onOpenBench}>{t(locale, "Open in test bench", "Im Prüfstand öffnen")}</button> : null}
        <button type="button" className="admin-panel__action-btn" data-testid="policy-impact-rerun" disabled={busy} onClick={() => void run()}>{t(locale, "Ask again", "Erneut prüfen")}</button>
      </div>
      <div className="admin-panel__section-header"><span>{t(locale, "Saved test cases with this policy", "Gespeicherte Testfälle mit dieser Richtlinie")}</span></div>
      {impact.cases ? <PolicyTestReport report={impact.cases} /> : null}
    </>
  );
}
