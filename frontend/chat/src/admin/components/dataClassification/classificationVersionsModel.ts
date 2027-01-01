// Classification policy versions: draft, review, test report, version list and refusal texts.
import { text as t, type Locale } from "../../../i18n/index";
import { readEffects } from "./classificationEffectsModel";
import { readCatalog, type CatalogLevel } from "./classificationLevelCatalog";
import type { LevelRules } from "./classificationMatrixRows";
import { isRecord, list, text } from "./classificationValueReaders";

export type ChangeLine = { level: string | null; rule: string; text: string };
export type TestReport = { total: number; failed: number; ok: boolean };
export type Review = { status: string; comment: string; canApprove: boolean };
export type VersionRow = {
  version: number;
  state: string;
  note: string | null;
  defaultLevel: string | null;
  changes: ChangeLine[];
  author: string | null;
  approvedBy: string | null;
  publishedAt: string | null;
  testReport: TestReport | null;
  review: Review | null;
};
export type DraftView = VersionRow & {
  levels: LevelRules[];
  levelCatalog: CatalogLevel[] | null;
  added: string[];
  removed: string[];
  affectedWorkspaces: number;
};
export type VersionsView = {
  effects: ReturnType<typeof readEffects>;
  publishedVersion: number | null;
  draft: DraftView | null;
  versions: VersionRow[];
  approvalRule: string;
  selfApproval: boolean;
};


function readReport(value: unknown): TestReport | null {
  if (!isRecord(value)) return null;
  return { total: Number(value.total) || 0, failed: Number(value.failed) || 0, ok: value.ok === true };
}

function readVersion(value: unknown): VersionRow | null {
  if (!isRecord(value) || typeof value.version !== "number") return null;
  const review = isRecord(value.review) ? value.review : null;
  return {
    version: value.version,
    state: text(value.state),
    note: text(value.note) || null,
    defaultLevel: text(value.default_level) || null,
    changes: list(value.changes).filter(isRecord).map((line) => ({
      level: text(line.level) || null, rule: text(line.rule), text: text(line.text),
    })),
    author: text(value.author) || null,
    approvedBy: text(value.approved_by) || null,
    publishedAt: text(value.published_at) || null,
    testReport: readReport(value.test_report),
    review: review ? { status: text(review.status), comment: text(review.comment), canApprove: review.can_approve === true } : null,
  };
}

export function readVersions(payload: unknown): VersionsView | null {
  if (!isRecord(payload)) return null;
  const draftRecord = isRecord(payload.draft) ? payload.draft : null;
  const draftBase = draftRecord ? readVersion(draftRecord) : null;
  const diff = draftRecord && isRecord(draftRecord.policy_diff) ? draftRecord.policy_diff : {};
  return {
    effects: readEffects(payload),
    publishedVersion: typeof payload.published_version === "number" ? payload.published_version : null,
    draft: draftRecord && draftBase ? {
      ...draftBase,
      levels: list(draftRecord.levels).filter(isRecord).map((item) => ({ level: text(item.level), rules: isRecord(item.rules) ? { ...item.rules } : {} })),
      levelCatalog: readCatalog(draftRecord.level_catalog),
      added: list(diff.added).map(text),
      removed: list(diff.removed).map(text),
      affectedWorkspaces: Number(draftRecord.affected_workspaces) || 0,
    } : null,
    versions: list(payload.versions).map(readVersion).filter((row): row is VersionRow => row !== null),
    approvalRule: text(payload.approval_rule) || "four_eyes",
    selfApproval: payload.self_approval === true,
  };
}

/** The draft bar sentence. */
export function draftBarText(view: VersionsView | null, locale: Locale = "en"): string {
  const version = view?.publishedVersion;
  const against = version ? t(locale, `published version ${version}`, `der veröffentlichten Version ${version}`)
    : t(locale, "the live policy", "der geltenden Richtlinie");
  const draft = view?.draft;
  if (!draft) return t(locale, `No changes against ${against}`, `Keine Änderungen gegenüber ${against}`);
  if (draft.state === "in_review") {
    return draft.review?.canApprove ? t(locale, "Submitted for review · you can approve it", "Zur Prüfung eingereicht · Sie können genehmigen")
      : t(locale, "Submitted for review · waiting for a second admin", "Zur Prüfung eingereicht · wartet auf einen zweiten Admin");
  }
  const count = draft.changes.length;
  const parts = [t(locale, `${count} ${count === 1 ? "change" : "changes"} against ${against}`,
    `${count} ${count === 1 ? "Änderung" : "Änderungen"} gegenüber ${against}`)];
  if (draft.testReport) {
    const passed = `${draft.testReport.total - draft.testReport.failed}/${draft.testReport.total}`;
    parts.push(t(locale, `${passed} test cases pass`, `${passed} Testfälle bestanden`));
  }
  parts.push(view?.selfApproval
    ? t(locale, "you may publish it yourself (Approval rule: single admin)", "Sie dürfen selbst veröffentlichen (Freigaberegel: einzelner Admin)")
    : t(locale, "needs a second admin", "braucht einen zweiten Admin"));
  return parts.join(" · ");
}

const STATE_BADGE: Record<string, { badge: string; en: string; de: string }> = {
  draft: { badge: "work-badge--attention", en: "Draft", de: "Entwurf" },
  in_review: { badge: "work-badge--running", en: "In review", de: "In Prüfung" },
  published: { badge: "work-badge--active", en: "Published", de: "Veröffentlicht" },
  retired: { badge: "work-badge--neutral", en: "Retired", de: "Abgelöst" },
};

/** A version's state as a badge; a state this UI does not know is shown as sent. */
export function stateBadge(state: string, locale: Locale = "en"): { badge: string; label: string } {
  const known = STATE_BADGE[state];
  return known ? { badge: known.badge, label: t(locale, known.en, known.de) } : { badge: "work-badge--neutral", label: state };
}

const VERSION_CODE_TEXT: Record<string, [string, string]> = {
  classification_draft_in_review: ["the draft is in review; withdraw it before changing it",
    "der Entwurf ist in Prüfung; ziehen Sie ihn zurück, bevor Sie ihn ändern"],
  classification_draft_missing: ["there is no open draft", "es gibt keinen offenen Entwurf"],
  classification_draft_unchanged: ["the draft has no changes against the published version",
    "der Entwurf enthält keine Änderungen gegenüber der veröffentlichten Version"],
  classification_draft_tests_failed: ["a saved policy test case fails with this draft",
    "ein gespeicherter Richtlinien-Testfall schlägt mit diesem Entwurf fehl"],
  classification_self_approval_not_allowed: ["under four-eyes another admin has to approve",
    "nach dem Vier-Augen-Prinzip muss ein anderer Admin genehmigen"],
  classification_review_already_decided: ["the review was already decided", "über die Prüfung wurde bereits entschieden"],
  classification_version_not_in_review: ["the version is not in review", "die Version ist nicht in Prüfung"],
  classification_default_level_unknown: ["the level for new Workspaces is not a known level",
    "die Stufe für neue Arbeitsbereiche ist nicht bekannt"],
};

export function versionErrorText(error: unknown, locale: Locale = "en"): string {
  const record = isRecord(error) ? error : null;
  if (record?.status === 403 && record.code !== "classification_self_approval_not_allowed") {
    return t(locale, "Only platform admins can change the classification policy.", "Nur Plattform-Admins können die Klassifizierungsrichtlinie ändern.");
  }
  const code = typeof record?.code === "string" ? record.code : "";
  const message = typeof record?.message === "string" ? record.message : "";
  const known = VERSION_CODE_TEXT[code];
  const reason = known ? t(locale, known[0], known[1]) : message || t(locale, "the request was refused", "die Anfrage wurde abgelehnt");
  return t(locale, `Not done: ${reason}.`, `Nicht ausgeführt: ${reason}.`);
}
