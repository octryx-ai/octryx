import type { ReactNode } from "react";

import type { Locale } from "../../i18n/index";

type RunPhaseHints = { browser: ReactNode; research: ReactNode; minSources: ReactNode; attempts: ReactNode; prSize: ReactNode };

function englishHints(researches: boolean): RunPhaseHints {
  return {
    browser: <>These phases get a browser of their own in this Workspace's runs, as <code>workflow.phase</code>, for
      example <code>epic-delivery.implement</code>. The browser may only open localhost of your own app.</>,
    research: <>These phases get <code>web_search</code> and <code>web_fetch</code>, must research before writing and
      cite their sources as URLs; two blocking checks (searches and distinct cited URLs).</>,
    minSources: <>How many searches/fetches and distinct cited URLs a research phase needs.
      {researches ? null : " Not in effect: add a research phase first."}</>,
    attempts: <>How often a red gate, pipeline or CI result sends the work back to the agent. Then the run stops as
      <code> checks_failed</code> with the failed checks, and a person decides.</>,
    prSize: <>A change over this many lines (lockfiles and binary files not counted) gets no pull request: the run
      pauses to split it into stories, or a Workspace admin opens it anyway. Empty: the workflow's limit
      (team-delivery 800); 0: no limit.</>,
  };
}

function germanHints(researches: boolean): RunPhaseHints {
  return {
    browser: <>Diese Phasen erhalten in den Läufen dieses Workspace einen eigenen Browser, als <code>workflow.phase</code>, zum
      Beispiel <code>epic-delivery.implement</code>. Der Browser darf nur localhost der eigenen App öffnen.</>,
    research: <>Diese Phasen erhalten <code>web_search</code> und <code>web_fetch</code>, müssen vor dem Schreiben recherchieren
      und ihre Quellen als URLs angeben; zwei blockierende Prüfungen (Suchen und verschiedene zitierte URLs).</>,
    minSources: <>Wie viele Suchen/Abrufe und verschiedene zitierte URLs eine Recherchephase braucht.
      {researches ? null : " Nicht wirksam: Fügen Sie zuerst eine Recherchephase hinzu."}</>,
    attempts: <>Wie oft ein rotes Gate-, Pipeline- oder CI-Ergebnis die Arbeit an den Agenten zurückgibt. Danach stoppt der Lauf als
      <code> checks_failed</code> mit den fehlgeschlagenen Prüfungen, und eine Person entscheidet.</>,
    prSize: <>Eine Änderung mit mehr Zeilen (ohne Lockfiles und Binärdateien) erhält keinen Pull Request: Der Lauf
      pausiert, damit sie in Storys aufgeteilt wird, oder ein Workspace-Admin öffnet ihn trotzdem. Leer: Limit des Workflows
      (team-delivery 800); 0: kein Limit.</>,
  };
}

/** The hints of the "Workflow runs on devices" fields; `researches`: at least one research phase is set. */
export const runPhaseHints = (locale: Locale, researches: boolean): RunPhaseHints =>
  (locale === "de" ? germanHints(researches) : englishHints(researches));
