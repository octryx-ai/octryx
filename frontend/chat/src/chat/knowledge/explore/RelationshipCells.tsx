import { text, useLocale } from "../../../i18n/index";
import type { ReactNode } from "react";
import { presentFact } from "../relationshipPresenter";
import { MATCH_LABELS, relationshipMatch, type ExploreFact } from "./exploreModel";

// The column's name travels with the value: on a phone the header row is hidden and the row reads as a card.
export function LabelledCell({ label, children }: { label: string; children: ReactNode }) {
  return <div className="knowledge-explore__cell" data-label={label}>{children}</div>;
}

export function EntityName({ name, onSelect }: { name: string; onSelect: (name: string) => void }) {
  // Opens this entity, not the row's subject: the click stays with the name.
  return <button type="button" className="knowledge-explore__link knowledge-relationships__entity"
    onClick={(event) => { event.stopPropagation(); onSelect(name); }}
    onKeyDown={(event) => event.stopPropagation()}>{name}</button>;
}

export function MatchCell({ fact, term }: { fact: ExploreFact; term: string }) {
  const locale = useLocale();
  const match = relationshipMatch(fact, term);
  if (!match) return null;
  return <LabelledCell label={text(locale, "Match", "Treffer")}>
    <span>{text(locale, MATCH_LABELS[match], { name: "Begriff im Namen", statement: "Begriff in der Aussage", related: "Verwandt, Begriff fehlt im Text" }[match])}</span>
    {match === "name" ? null : <span className="knowledge-explore__statement">{presentFact(fact, locale).headline}</span>}
  </LabelledCell>;
}
