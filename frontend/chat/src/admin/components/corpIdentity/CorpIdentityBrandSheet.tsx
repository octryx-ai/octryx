import { text as t, useLocale } from "../../../i18n/index";
import "./corpIdentity.css";

type Brief = Record<string, unknown> | null;

function asRecord(value: unknown): Record<string, unknown> {
  return value && typeof value === "object" ? (value as Record<string, unknown>) : {};
}

function Swatches({ colors }: { colors: Record<string, unknown> }) {
  const entries = Object.entries(colors).filter((entry): entry is [string, string] => typeof entry[1] === "string");
  if (entries.length === 0) return <span className="admin-panel__cell--muted">—</span>;
  return (
    <div className="corp-swatches">
      {entries.map(([slot, hex]) => (
        <div key={slot} className="corp-swatch" title={`${slot} ${hex}`}>
          {/* The one dynamic value: the extracted colour itself. */}
          <div className="corp-swatch__color" style={{ background: hex }} />
          <div className="corp-swatch__hex">{hex}</div>
        </div>
      ))}
    </div>
  );
}

function AccentsPerMedium({ accents }: { accents: Record<string, unknown> }) {
  const locale = useLocale();
  return (
    <div>
      <div className="corp-identity-detail__label">{t(locale, "Accents per medium", "Akzentfarben je Medium")}</div>
      <div className="corp-brand__accents">
        {Object.entries(accents).map(([medium, colors]) => (
          <div key={medium}>
            <div className="corp-brand__medium">{medium}</div>
            <Swatches colors={asRecord(colors)} />
          </div>
        ))}
      </div>
    </div>
  );
}

function BrandAssets({ profileId, assets }: { profileId: string; assets: Record<string, unknown> }) {
  const locale = useLocale();
  const counts = asRecord(assets.counts);
  const logos = Array.isArray(assets.logos) ? (assets.logos as Record<string, unknown>[]) : [];
  const assetUrl = (path: string) =>
    `/admin/chat/api/panel/corp-identities/${encodeURIComponent(profileId)}/asset?path=${encodeURIComponent(path)}`;
  return (
    <div>
      <div className="corp-identity-detail__label">
        {t(locale, "Assets · ", "Bildmaterial · ")}{String(counts.logos ?? 0)}{t(locale, " logos · ", " Logos · ")}{String(counts.icons ?? 0)}{t(locale, " icons · ", " Icons · ")}{String(counts.images ?? 0)}{t(locale, " images", " Bilder")}
      </div>
      {logos.length > 0 ? (
        <div className="corp-brand__logos">
          {logos.slice(0, 6).map((logo, index) => (
            <img key={index} className="corp-brand__logo" src={assetUrl(String(logo.path ?? ""))} alt={String(logo.name ?? "logo")} />
          ))}
        </div>
      ) : null}
    </div>
  );
}

// The corporate identity extracted from a profile's templates (fonts, neutrals, accents per medium, assets). Read-only
// (no manual overrides: document generation and the prompt read the templates) — change the templates to change
// the identity.
export function CorpIdentityBrandSheet({ profileId, brief }: { profileId: string; brief: Brief }) {
  const locale = useLocale();
  const title = t(locale, "Corporate identity", "Erscheinungsbild");
  if (!brief) {
    return (
      <section className="user-edit-panel__section">
        <p className="user-edit-panel__section-label">{title}</p>
        <p className="admin-panel__hint">{t(locale, "Being extracted from this profile's templates…", "Wird aus den Vorlagen dieses Profils ausgelesen…")}</p>
      </section>
    );
  }
  const fonts = asRecord(brief.fonts);
  const neutrals = asRecord(brief.neutrals);
  const accents = asRecord(brief.accents_by_medium);
  const summary = asRecord(brief.summary);
  const conflicts = Array.isArray(brief.conflicts) ? brief.conflicts : [];
  const media = Array.isArray(summary.media) ? (summary.media as string[]).join(" · ") : "—";

  return (
    <section className="user-edit-panel__section" data-testid="corp-brand-sheet">
      <div className="corp-brand__head">
        <p className="user-edit-panel__section-label">{title}</p>
        <div className="corp-brand__badges">
          <span className="task-item__badge task-item__badge--secondary">{String(summary.source_count ?? "0")}{t(locale, " templates", " Vorlagen")}</span>
          <span className="task-item__badge task-item__badge--secondary">{media}</span>
          <span className={`task-item__badge ${conflicts.length ? "" : "task-item__badge--secondary"}`}>
            {conflicts.length} {conflicts.length === 1 ? t(locale, "conflict", "Konflikt") : t(locale, "conflicts", "Konflikte")}
          </span>
        </div>
      </div>
      <div className="corp-brand__body">
        <div>
          <div className="corp-identity-detail__label">{t(locale, "Font & neutrals", "Schrift und neutrale Farben")}</div>
          <p className="corp-brand__font">{typeof fonts.major === "string" && fonts.major ? fonts.major
            : t(locale, "No font found in the templates.", "In den Vorlagen wurde keine Schrift gefunden.")}</p>
          <Swatches colors={neutrals} />
        </div>
        {Object.keys(accents).length > 0 ? <AccentsPerMedium accents={accents} /> : null}
        <BrandAssets profileId={profileId} assets={asRecord(brief.assets)} />
      </div>
    </section>
  );
}
