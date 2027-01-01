// Octryx Mobile: notifications on this phone (Web Push through Apple's push service). iOS offers push only
// to a Home Screen app, and asks for permission only after a tap, so turning it on is a button here.

import { useEffect, useState } from "react";
import { text, useLocale, type Locale } from "../i18n/index";
import {
  deletePush,
  loadPush,
  savePush,
  type PushRules,
  type PushState,
} from "./mobileApi";
import { applicationServerKey, pushSupport } from "./mobilePush";

type Words = Record<Locale, string>;

const GROUPS: { key: keyof PushRules; label: Words; hint: Words }[] = [
  {
    key: "needs_you",
    label: { en: "Needs you", de: "Wartet auf Sie" },
    hint: { en: "Approvals, questions, seat and budget limits", de: "Freigaben, Fragen, Seat- und Budgetlimits" },
  },
  // Run and device problems (activity problems) arrive through this group as push.
  {
    key: "problem",
    label: { en: "Problems", de: "Probleme" },
    hint: {
      en: "Your runs and device jobs that are stuck or failed",
      de: "Ihre Läufe und Geräteaufträge, die hängen oder fehlgeschlagen sind",
    },
  },
  { key: "done", label: { en: "Done", de: "Erledigt" }, hint: { en: "Finished work", de: "Abgeschlossene Arbeit" } },
];

// Kept as a value, so an open message follows the language.
type PushProblem = "load" | "blocked" | "failed";

const PROBLEMS: Record<PushProblem, Words> = {
  load: {
    en: "Notification settings could not be loaded.",
    de: "Die Benachrichtigungseinstellungen konnten nicht geladen werden.",
  },
  blocked: {
    en: "Notifications are blocked. Allow them for Octryx in the iPhone's Settings.",
    de: "Benachrichtigungen sind blockiert. Erlauben Sie sie für Octryx in den Einstellungen des iPhones.",
  },
  failed: { en: "That did not work. Try again.", de: "Das hat nicht funktioniert. Versuchen Sie es erneut." },
};

async function subscribeHere(publicKey: string): Promise<PushSubscription> {
  const registration = await navigator.serviceWorker.ready;
  const existing = await registration.pushManager.getSubscription();
  if (existing) return existing;
  return registration.pushManager.subscribe({
    userVisibleOnly: true,
    applicationServerKey: applicationServerKey(publicKey),
  });
}

function PushSwitches({ state, busy, turnOff, toggle }: {
  state: PushState;
  busy: boolean;
  turnOff: () => Promise<void>;
  toggle: (key: keyof PushRules) => unknown;
}) {
  const locale = useLocale();
  return (
    <>
      <ul className="m-switches">
        {GROUPS.map((group) => (
          <li key={group.key}>
            <label>
              <span>
                <strong>{group.label[locale]}</strong>
                <small>{group.hint[locale]}</small>
              </span>
              <input
                type="checkbox"
                role="switch"
                checked={state.rules[group.key]}
                disabled={busy}
                onChange={() => void toggle(group.key)}
              />
            </label>
          </li>
        ))}
      </ul>
      <button
        type="button"
        className="m-secondary m-full"
        disabled={busy}
        onClick={() => void turnOff()}
      >
        {text(locale, "Turn off notifications", "Benachrichtigungen ausschalten")}
      </button>
    </>
  );
}

// What the section shows: loading, why notifications are not possible here, the button to turn them on, or the switches.
function PushBody({ state, error, support, busy, turnOn, turnOff, toggle }: {
  state: PushState | null;
  error: string;
  support: ReturnType<typeof pushSupport>;
  busy: boolean;
  turnOn: () => Promise<void>;
  turnOff: () => Promise<void>;
  toggle: (key: keyof PushRules) => unknown;
}) {
  const locale = useLocale();
  if (!state) {
    return <p className="m-muted">{error || text(locale, "Loading…", "Wird geladen…")}</p>;
  } else if (!state.configured) {
    return (
      <p className="m-muted">
        {text(locale, "Notifications are not set up on this platform yet.",
          "Benachrichtigungen sind auf dieser Plattform noch nicht eingerichtet.")}
      </p>
    );
  } else if (support === "home-screen") {
    return (
      <p className="m-muted">
        {text(locale,
          "Add Octryx to your Home Screen first (Share, then Add to Home Screen), and open it from there.",
          "Fügen Sie Octryx zuerst zum Home-Bildschirm hinzu (Teilen, dann „Zum Home-Bildschirm“) und öffnen Sie es von dort.")}
      </p>
    );
  } else if (support === "unsupported") {
    return (
      <p className="m-muted">
        {text(locale, "This browser cannot show notifications.", "Dieser Browser kann keine Benachrichtigungen anzeigen.")}
      </p>
    );
  } else if (!state.subscribed) {
    return (
      <button
        type="button"
        className="m-primary m-full"
        disabled={busy}
        onClick={() => void turnOn()}
      >
        {text(locale, "Turn on notifications", "Benachrichtigungen einschalten")}
      </button>
    );
  }
  return <PushSwitches state={state} busy={busy} turnOff={turnOff} toggle={toggle} />;
}

// Asks for permission, subscribes this phone and saves the subscription with the current rules.
async function turnOnHere(state: PushState | null) {
  const permission = await Notification.requestPermission();
  if (permission !== "granted")
    throw Object.assign(new Error("denied"), { name: "NotAllowedError" });
  const subscription = await subscribeHere(state?.public_key ?? "");
  return savePush({
    subscription: subscription.toJSON(),
    rules: state?.rules,
  });
}

async function turnOffHere() {
  const registration = await navigator.serviceWorker.ready;
  const subscription = await registration.pushManager.getSubscription();
  await subscription?.unsubscribe().catch(() => false);
  return deletePush();
}

export function PushSettings() {
  const [state, setState] = useState<PushState | null>(null);
  const [busy, setBusy] = useState(false);
  const [problem, setProblem] = useState<PushProblem | null>(null);
  const locale = useLocale();
  const error = problem ? PROBLEMS[problem][locale] : "";
  const support = pushSupport(window, navigator);

  useEffect(() => {
    loadPush().then(setState, () => setProblem("load"));
  }, []);

  const run = async (work: () => Promise<PushState>) => {
    setBusy(true);
    setProblem(null);
    try {
      setState(await work());
    } catch (reason) {
      setProblem((reason as Error).name === "NotAllowedError" ? "blocked" : "failed");
    } finally {
      setBusy(false);
    }
  };

  const turnOn = () => run(() => turnOnHere(state));

  const turnOff = () => run(turnOffHere);

  const toggle = (key: keyof PushRules) =>
    state &&
    run(() =>
      savePush({ rules: { ...state.rules, [key]: !state.rules[key] } }),
    );

  const body = (
    <PushBody state={state} error={error} support={support} busy={busy} turnOn={turnOn} turnOff={turnOff} toggle={toggle} />
  );
  return (
    <section className="m-push" aria-labelledby="m-push-title">
      <h2 id="m-push-title" className="m-section">
        {text(locale, "Notifications", "Benachrichtigungen")}
      </h2>
      {body}
      {error && state && (
        <p className="m-error" role="alert">
          {error}
        </p>
      )}
    </section>
  );
}
