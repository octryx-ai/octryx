// The scripted model's answer to the flow generator (backend services/flows/generation_prompt.py): one JSON object
// {blocks, gaps, schedule} over exactly the block kinds and sources the generator listed. "valid" reads every listed
// source, writes the brief once and asks before it is used when the description asks to check it; what nothing
// listed covers (posting it) is a gap. "invalid" is the same line reading a source that is not connected, which the
// generator's validator refuses and asks again.

export const GENERATION_MARK = "into a flow for the Octryx flow editor";
export const UNCONNECTED_SOURCE = "zendesk";
// The support part of the owner's daily brief: the service desk source, named so a person finds it in the line.
export const SUPPORT_TITLE = "New customer requests";

const titleOf = (source) => (source.key === "jsm" ? SUPPORT_TITLE : String(source.title || source.key).slice(0, 120));

export function isGeneration(system) {
  return system.includes(GENERATION_MARK);
}

export function generationAnswer(userText, mode) {
  let asked = {};
  try {
    asked = JSON.parse(userText || "{}");
  } catch {
    asked = {};
  }
  const description = String(asked.description || "");
  const kinds = new Set((asked.block_kinds || []).map((kind) => kind.kind));
  const sources = (asked.sources || []).map((source) => ({ key: source.key, title: source.title }));
  if (mode === "invalid") sources.push({ key: UNCONNECTED_SOURCE, title: "Zendesk" });
  const blocks = sources.filter(() => kinds.has("gather")).map((source) => ({
    kind: "gather", source: source.key, title: titleOf(source), query: { since: "-24h" } }));
  blocks.push({ kind: "compose", instruction: "Write the team's daily: what happened, what is planned and by whom, "
    + "problems and blockers, new customer requests. Every point names its item." });
  if (/\b(check|approve|confirm)\b/i.test(description) && kinds.has("approval")) {
    blocks.push({ kind: "approval", question: "Use this brief?" });
  }
  const gaps = /\bpost\b/i.test(description)
    ? [{ need: "post it to the team", missing: "a place to post, picked in the editor" }] : [];
  return JSON.stringify({ blocks, gaps, schedule: { cron: "0 8 * * mon-fri", timezone: "Europe/Zurich" } });
}
