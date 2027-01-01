import { useAdminNavigation } from "../../../features/navigation/adminNavigation";
import type { AdminTab } from "../../../features/governance/adminPanelTypes.governance";
import { text, useLocale } from "../../../i18n/index";
import "./areaPurpose.css";

export type AreaPurposeLink = { tab: AdminTab; label: string };

type Props = { links?: AreaPurposeLink[] };

// Links to the related pages, shown under the shell's page title. The page's purpose and "when to
// use" are in the page's help (help/<area>/<page>.md), not on the page.
export function AreaPurpose({ links = [] }: Props) {
  const { openAdminTab } = useAdminNavigation();
  const locale = useLocale();
  if (!links.length) return null;
  return (
    <div className="area-purpose">
      <nav className="area-purpose__links" aria-label={text(locale, "Related pages", "Verwandte Seiten")}>
        <span className="area-purpose__label">{text(locale, "Related", "Verwandt")}</span>
        {links.map((link) => (
          <button key={link.tab} type="button" className="area-purpose__link" onClick={() => openAdminTab(link.tab)}>
            {link.label}
          </button>
        ))}
      </nav>
    </div>
  );
}
