import { text, useLocale, type Locale } from "../../i18n/index";
import { TEAMS_TARGET_EXAMPLES, describeTeamsTarget, type TeamsTargetDescription } from "../shell/channelDeliveryTarget";
import { channelTargetText } from "./channelTargetText";

type AdminChannelTargetFieldProps = {
  target: string;
  setTarget: (value: string) => void;
};

function TargetFormats({ locale }: { locale: Locale }) {
  return (
    <div className="admin-form-help" id="delivery-target-formats">
      {text(locale, "Use one of two formats, parts separated by ", "Verwenden Sie eines von zwei Formaten, Teile getrennt durch ")}<code>|</code>:
      <ul className="admin-channels__formats">
        {TEAMS_TARGET_EXAMPLES.map((example) => (
          <li key={example.format}>
            <strong>{channelTargetText(locale, example.kind)}:</strong> <code>{example.format}</code>
            <div className="admin-channels__example">
              {text(locale, "Example: ", "Beispiel: ")}<code>{example.example}</code>
            </div>
          </li>
        ))}
      </ul>
      {text(locale, "The service URL and IDs come from the Teams bot conversation or channel link.",
        "Dienst-URL und IDs stammen aus der Teams-Bot-Unterhaltung oder dem Kanallink.")}
    </div>
  );
}

function TargetParts({ locale, description }: {
  locale: Locale;
  description: Extract<TeamsTargetDescription, { state: "valid" }>;
}) {
  return (
    <dl className="admin-channels__parts" aria-label={text(locale, "Recognised target parts", "Erkannte Teile des Ziels")}>
      <div>
        <dt>{text(locale, "Type", "Typ")}</dt>
        <dd>{channelTargetText(locale, description.kind)}</dd>
      </div>
      {description.parts.map((part) => (
        <div key={part.label}>
          <dt>{channelTargetText(locale, part.label)}</dt>
          <dd>
            <code>{part.value}</code>
          </dd>
        </div>
      ))}
    </dl>
  );
}

// The Teams target stays one pipe-separated value (the stored format); the
// field explains both formats with an example and names each recognised part.
export function AdminChannelTargetField({ target, setTarget }: AdminChannelTargetFieldProps) {
  const locale = useLocale();
  const description = describeTeamsTarget(target);
  return (
    <div className="admin-form-field admin-form-grid__full">
      <label className="admin-form-field__label" htmlFor="delivery-target-value">
        {text(locale, "Teams target", "Teams-Ziel")}
      </label>
      <input
        id="delivery-target-value"
        value={target}
        onChange={(event) => setTarget(event.target.value)}
        placeholder={TEAMS_TARGET_EXAMPLES[1].format}
        spellCheck={false}
        aria-describedby="delivery-target-formats"
      />
      <TargetFormats locale={locale} />
      {description.state === "valid" ? <TargetParts locale={locale} description={description} /> : null}
      {description.state === "invalid" ? (
        <span className="admin-panel__form-error" role="alert">
          {channelTargetText(locale, description.message)}
        </span>
      ) : null}
    </div>
  );
}
