import type { ReactNode } from "react";

import { SettingsDrawer } from "../../../features/projectsTab/SettingsDrawer";
import { text, useLocale } from "../../../i18n/index";

/** The help drawer of the Skills page, in the chosen language. */
export function SkillsHelpDrawer({ onClose, onSources, onWorkspaces }: {
  onClose: () => void;
  onSources: () => void;
  onWorkspaces: () => void;
}) {
  const locale = useLocale();
  return (
    <SettingsDrawer eyebrow={text(locale, "Help", "Hilfe")} title="Skills" size="detail" onClose={onClose}>
      <div className="skills__help" data-testid="skills-help-drawer">
        {locale === "de" ? <GermanHelp /> : <EnglishHelp />}
        <div className="policies__row">
          <button type="button" className="admin-panel__action-btn" onClick={onSources}>
            {text(locale, "Sources & updates", "Quellen und Updates")}</button>
          <button type="button" className="admin-panel__action-btn" onClick={onWorkspaces}>
            {text(locale, "Assign skills to a Workspace", "Skills einem Workspace zuweisen")}</button>
        </div>
      </div>
    </SettingsDrawer>
  );
}

function HelpSection({ title, children }: { title: string; children: ReactNode }) {
  return <section className="work-detail__section"><h3>{title}</h3>{children}</section>;
}

function Code({ children }: { children: ReactNode }) {
  return <span className="admin-policy-inline-code">{children}</span>;
}

function EnglishHelp() {
  return (
    <>
      <HelpSection title="What a skill is">
        <p>A folder in the open <b>Agent Skills</b> format: a <Code>SKILL.md</Code> with a
          name and a description, plus optional reference files. The agent sees only the name and description until a task
          matches; then it loads the instructions, and reference files only when it needs them.</p>
      </HelpSection>
      <HelpSection title="Where skills appear">
        <ul>
          <li><b>Platform chat</b>: agents find assigned skills with <Code>skill_search</Code> and
            load them with <Code>skill_get</Code>.</li>
          <li><b>octryx-claude</b>: the launcher delivers the Workspace&apos;s assigned skills as the <Code>octryx</Code> plugin
            at every session start; they are invoked as <Code>/octryx:&lt;skill&gt;</Code> or by the model.</li>
        </ul>
      </HelpSection>
      <HelpSection title="Plugins that are not skills">
        <p>A Claude Code plugin can bring skills, commands, agents, hooks and MCP servers. The catalog imports the <b>skills</b>;
          an <b>MCP server</b> becomes a reviewed MCP server entry that only runs where the Workspace MCP policy allows it.
          Commands, agents and hooks are listed and never imported.</p>
      </HelpSection>
      <HelpSection title="Publishing">
        <p>Edits and upstream updates always create a draft. A draft is published only after a second platform admin approves
          it (four-eyes). Published versions are immutable; rollback creates a new draft from an earlier version.</p>
      </HelpSection>
      <HelpSection title="Skills never widen permissions">
        <p><Code>allowed-tools</Code>, <Code>hooks</Code> and
          shell blocks in a SKILL.md are not delivered. Scripts are withheld unless a platform admin allows them for that version.
          Every tool call still goes through the Workspace tool policy and the platform policies.</p>
      </HelpSection>
      <HelpSection title="Updates from upstream">
        <p>&quot;Check for updates&quot; reads the source. &quot;Review update&quot; shows the upstream changes and your local
          customizations side by side; non-overlapping changes are merged, overlapping ones are conflicts you resolve before
          submitting.</p>
      </HelpSection>
    </>
  );
}

function GermanHelp() {
  return (
    <>
      <HelpSection title="Was ein Skill ist">
        <p>Ein Ordner im offenen Format <b>Agent Skills</b>: eine <Code>SKILL.md</Code> mit Name und Beschreibung,
          dazu optionale Referenzdateien. Der Agent sieht nur Name und Beschreibung, bis eine Aufgabe passt; dann lädt er die
          Anweisungen und Referenzdateien nur bei Bedarf.</p>
      </HelpSection>
      <HelpSection title="Wo Skills erscheinen">
        <ul>
          <li><b>Plattform-Chat</b>: Agenten finden zugewiesene Skills mit <Code>skill_search</Code> und
            laden sie mit <Code>skill_get</Code>.</li>
          <li><b>octryx-claude</b>: Der Launcher liefert die zugewiesenen Skills des Workspace bei jedem Sitzungsstart als
            Plugin <Code>octryx</Code> aus; aufgerufen werden sie mit <Code>/octryx:&lt;skill&gt;</Code> oder vom Modell.</li>
        </ul>
      </HelpSection>
      <HelpSection title="Plugins, die keine Skills sind">
        <p>Ein Claude-Code-Plugin kann Skills, Befehle, Agenten, Hooks und MCP-Server mitbringen. Der Katalog importiert
          die <b>Skills</b>; ein <b>MCP-Server</b> wird zu einem geprüften MCP-Server-Eintrag, der nur dort läuft, wo die
          MCP-Richtlinie des Workspace es erlaubt. Befehle, Agenten und Hooks werden aufgelistet und nie importiert.</p>
      </HelpSection>
      <HelpSection title="Veröffentlichen">
        <p>Bearbeitungen und Upstream-Updates erzeugen immer einen Entwurf. Ein Entwurf wird erst veröffentlicht, nachdem ein
          zweiter Plattform-Admin ihn freigegeben hat (Vier-Augen-Prinzip). Veröffentlichte Versionen sind unveränderlich;
          beim Zurücksetzen entsteht ein neuer Entwurf aus einer früheren Version.</p>
      </HelpSection>
      <HelpSection title="Skills erweitern nie Berechtigungen">
        <p><Code>allowed-tools</Code>, <Code>hooks</Code> und Shell-Blöcke in einer SKILL.md werden nicht ausgeliefert.
          Skripte werden zurückgehalten, sofern ein Plattform-Admin sie nicht für diese Version erlaubt. Jeder Tool-Aufruf
          durchläuft weiterhin die Tool-Richtlinie des Workspace und die Plattformrichtlinien.</p>
      </HelpSection>
      <HelpSection title="Updates aus dem Upstream">
        <p>„Check for updates“ liest die Quelle. „Update prüfen“ zeigt die Upstream-Änderungen und Ihre lokalen Anpassungen
          nebeneinander; Änderungen ohne Überschneidung werden zusammengeführt, überlappende sind Konflikte, die Sie vor dem
          Einreichen lösen.</p>
      </HelpSection>
    </>
  );
}
