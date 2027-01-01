// "Handbook vs. reality" lists: every item cites the manual page/section and the file line.
import type { ReactNode } from "react";

import { useLocale } from "../../../i18n/index";
import { EntityGraphCitation } from "../entityGraph/EntityGraphCitation";
import { handbookCopy } from "./HandbookReportViewCopy";
import type { HandbookCopy } from "./HandbookReportViewCopy";
import type { FindingItem, HandbookReport, ParameterItem, StructuredCitation } from "./structuredGraphApi";
import { findingPlace } from "./StructuredProfileCopy";
import type { FindingKind, ProfileTarget } from "./structuredProfileModel";

type OpenProfile = (target: ProfileTarget) => void;
type Context = { workspaceId: string; copy: HandbookCopy };

function Cite({ citation, workspaceId, copy }: Context & { citation: StructuredCitation | null }) {
  return citation ? <EntityGraphCitation evidence={citation} workspaceId={workspaceId} />
    : <div className="admin-panel__note">{copy.noCitation}</div>;
}

function Hints({ hints, ...context }: Context & { hints: ParameterItem[] }) {
  return hints.length ? <div className="admin-panel__note">
    {context.copy.sameName}{" "}
    {hints.map((hint) => (
      <span key={hint.parameter}>{hint.parameter}{context.copy.defaultNote(hint.default)}
        <Cite citation={hint.citation} {...context} /></span>
    ))}
  </div> : null;
}

function Variants({ item, copy }: { item: FindingItem; copy: HandbookCopy }) {
  const note = copy.variants(item.variants);
  return note ? <div className="admin-panel__note">{note}</div> : null;
}

function shown(item: FindingItem, copy: HandbookCopy): string {
  const value = copy.value(item.value, item.redacted);
  return item.resolved_value ? `${value} = ${item.resolved_value}` : value;
}

// Opens the profile field that decides how this finding is read.
function ProfileJump({ kind, subject, index, onOpen, copy }: {
  kind: FindingKind; subject: string; index: number; onOpen: OpenProfile; copy: HandbookCopy;
}) {
  const { field, label } = findingPlace(useLocale(), kind);
  const id = `handbook-finding-${kind}-${index}`;
  return (
    <div className="phase20-sources__jump">
      <button type="button" id={id} className="ds-link-button" data-profile-field={field} aria-label={copy.checkFor(label, subject)}
        onClick={() => onOpen({ kind, subject, returnId: id })}>{copy.check(label)}</button>
    </div>
  );
}

type Section = { label: string; heading?: string; items: ReactNode[] };

export function HandbookReportView({ report, workspaceId, onOpenProfile }: {
  report: HandbookReport; workspaceId: string; onOpenProfile?: OpenProfile;
}) {
  const copy = handbookCopy(useLocale());
  const context: Context = { workspaceId, copy };
  const jump = (kind: FindingKind, subject: string, index: number) => (
    onOpenProfile ? <ProfileJump kind={kind} subject={subject} index={index} onOpen={onOpenProfile} copy={copy} /> : null
  );
  const sections: Section[] = [
    { label: copy.undocumented, items: (report.undocumented_in_known_section ?? []).map((item, index) =>
      undocumentedItem(item, context, jump("undocumented", item.setting, index))) },
    { label: copy.unknownSection, items: (report.unknown_section ?? []).map((item, index) =>
      unknownSectionItem(item, context, jump("unknownSection", item.section || item.file, index))) },
    { label: copy.deviation, items: (report.deviations ?? []).map((item, index) =>
      deviationItem(item, context, jump("deviation", item.setting, index))) },
    { label: copy.placeholder, heading: copy.placeholderHeading, items: (report.unresolved_placeholders ?? []).map((item, index) =>
      placeholderItem(item, context, jump("placeholder", item.setting, index))) },
    { label: copy.inconsistency, items: (report.inconsistencies ?? []).map((item, index) =>
      inconsistencyItem(item, context, jump("inconsistency", item.setting, index))) },
    { label: copy.unused, items: (report.documented_unused ?? []).map((item, index) =>
      unusedItem(item, context, jump("unused", item.parameter, index))) },
  ];
  const found = sections.filter((section) => section.items.length);
  const empty = sections.filter((section) => !section.items.length);
  return (
    <div className="admin-panel__stack">
      <p className="knowledge-page__text" role="status">{copy.summary(report)}</p>
      {found.map((section) => (
        <section key={section.label} aria-label={section.label} className="knowledge-page__block">
          <h3 className="knowledge-page__subtitle">{section.heading ?? section.label}</h3>
          <ul className="knowledge-page__findings">{section.items}</ul>
        </section>
      ))}
      {empty.length ? (
        <p className="knowledge-page__text" data-testid="handbook-nothing-found">
          {found.length ? copy.nothingFor(empty.map((section) => section.label).join(" · ")) : copy.noFindings}
        </p>
      ) : null}
    </div>
  );
}

// A setting the manual does not document, in a section it knows.
function undocumentedItem(item: HandbookReport["undocumented_in_known_section"][number], context: Context, jump: ReactNode) {
  return (
    <li key={`${item.file}:${item.line}`}>
      <strong>{item.setting}</strong> = {shown(item, context.copy)} {context.copy.place(item)}
      <Cite citation={item.citation} {...context} />
      <Variants item={item} copy={context.copy} />
      <Hints hints={item.name_matches} {...context} />
      {jump}
    </li>
  );
}

// A section the manual does not know, with its first keys.
function unknownSectionItem(item: HandbookReport["unknown_section"][number], context: Context, jump: ReactNode) {
  const keys = `${item.keys.slice(0, 12).join(", ")}${item.key_count > 12 ? ", …" : ""}`;
  return (
    <li key={`${item.file}:${item.line}`}>
      <strong>{item.section ? `[${item.section}]` : item.file}</strong> {context.copy.place(item)}: {context.copy.keys(item.key_count, keys)}
      {item.variant_files.length ? <div className="admin-panel__note">{context.copy.alsoIn(item.variant_files.join(", "))}</div> : null}
      <Cite citation={item.citation} {...context} />
      <Hints hints={item.name_matches} {...context} />
      {jump}
    </li>
  );
}

// A value that differs from the documented default.
function deviationItem(item: HandbookReport["deviations"][number], context: Context, jump: ReactNode) {
  return (
    <li key={`${item.file}:${item.line}`}>
      <strong>{item.setting}</strong> = {shown(item, context.copy)}{context.copy.documentedDefault(item.component, item.documented)}
      <Cite citation={item.citation} {...context} />
      <Cite citation={item.documented.citation} {...context} />
      <Variants item={item} copy={context.copy} />
      {jump}
    </li>
  );
}

// A value with a placeholder that nothing defines.
function placeholderItem(item: HandbookReport["unresolved_placeholders"][number], context: Context, jump: ReactNode) {
  return (
    <li key={`${item.file}:${item.line}`}>
      <strong>{item.setting}</strong> = {context.copy.value(item.value, item.redacted)}
      {context.copy.undefinedIn(item.component, item.placeholders.join(", "))}
      <Cite citation={item.citation} {...context} />
      <Variants item={item} copy={context.copy} />
      {jump}
    </li>
  );
}

// One setting with its values across the components.
function inconsistencyItem(group: HandbookReport["inconsistencies"][number], context: Context, jump: ReactNode) {
  return (
    <li key={group.setting}><strong>{group.setting}</strong>
      <ul>{group.values.map((value) => (
        <li key={`${value.file}:${value.line}`}>{value.component}: {context.copy.value(value.value, value.redacted)}
          {value.compared_value && value.compared_value !== value.value ? ` = ${value.compared_value}` : ""}
          <Cite citation={value.citation} {...context} />
          <Variants item={value} copy={context.copy} /></li>
      ))}</ul>
      {jump}
    </li>
  );
}

// A documented parameter that no file sets.
function unusedItem(item: HandbookReport["documented_unused"][number], context: Context, jump: ReactNode) {
  return (
    <li key={item.parameter}><strong>{item.parameter}</strong>{context.copy.defaultNote(item.default)}{context.copy.notSetIn(item.files.join(", "))}
      <Cite citation={item.citation} {...context} />
      {jump}</li>
  );
}
