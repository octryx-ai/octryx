import { useLocale } from "../../../i18n/index";
import type { RepositoryLabel } from "./repositoryNames";
import type { Place } from "./systemMapModel";
import { placeName } from "./systemMapWords";

/** Shows the short label; assistive technology and the tooltip get the full name. */
export function RepositoryName({ label: { short, full } }: { label: RepositoryLabel }) {
  if (short === full) return <>{full}</>;
  return (
    <>
      <span aria-hidden="true" title={full}>{short}</span>
      <span className="ds-visually-hidden">{full}</span>
    </>
  );
}

export function PlaceName({ place }: { place: Place }) {
  const locale = useLocale();
  return place.kind === "repository" ? <RepositoryName label={{ short: place.label, full: place.name }} /> : <>{placeName(locale, place)}</>;
}
