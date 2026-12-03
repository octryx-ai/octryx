// A scripted model for the no-code acceptance: an OpenAI-compatible chat-completions endpoint. A Compose call (its
// system prompt asks for {"brief", "cited"}) gets a brief that names every gathered item by id, one section per
// step that gathered it; a flow-generation call gets a line of blocks (flow-generation-answer.mjs), valid unless the
// spec queued "invalid" answers (`script`, or POST /__stub/script {"answers": [...]}); any other call gets a short
// plain answer. A Compose whose instruction says NO_BRIEF gets an answer that is no brief, so its run fails (the
// trigger acceptance's failing flow). No real model, no key.
//
//   node tests/e2e/support/brief-model-stub.mjs --port 18663   (standalone, e.g. behind LiteLLM in a compose pod)
//   import { startBriefModel } from "./support/brief-model-stub.mjs"   (in-process, from a spec)
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

import { generationAnswer, isGeneration } from "./flow-generation-answer.mjs";

export const BRIEF_MODEL = "brief-stub";
export const BRIEF_HEADING = "Daily brief";
export const NO_BRIEF = "NO_BRIEF";
const USAGE = { prompt_tokens: 1200, completion_tokens: 180, total_tokens: 1380 };

const textOf = (content) =>
  Array.isArray(content) ? content.map((part) => part?.text ?? "").join(" ") : String(content ?? "");

export function briefAnswer(messages) {
  const system = messages.filter((message) => message.role === "system").map((message) => textOf(message.content)).join(" ");
  if (!system.includes('"cited"')) return null;
  const user = [...messages].reverse().find((message) => message.role === "user");
  let gathered = {};
  try {
    gathered = JSON.parse(textOf(user?.content) || "{}");
  } catch {
    gathered = {};
  }
  const lines = [`# ${BRIEF_HEADING}`, ""];
  const cited = [];
  for (const [step, entry] of Object.entries(gathered)) {
    lines.push(`## ${entry?.title || step}`);
    const items = Array.isArray(entry?.items) ? entry.items : [];
    for (const item of items) {
      cited.push(String(item.id));
      const who = item.assignee ? ` (${item.assignee})` : "";
      lines.push(`- [${item.id}] ${item.title || item.id}: ${item.status || "open"}${who}`);
    }
    if (!items.length) lines.push("- nothing new");
    lines.push("");
  }
  return JSON.stringify({ brief: lines.join("\n").trim(), cited });
}

function send(response, status, body, type = "application/json") {
  const data = typeof body === "string" ? body : JSON.stringify(body);
  response.writeHead(status, { "Content-Type": type, "Content-Length": Buffer.byteLength(data) });
  response.end(data);
}

function completion(body, answer) {
  const model = body.model || BRIEF_MODEL;
  const message = { role: "assistant", content: answer };
  const created = Math.floor(Date.now() / 1000);
  if (!body.stream) {
    return { type: "application/json", body: { id: "chatcmpl-stub", object: "chat.completion", created, model,
      usage: USAGE, choices: [{ index: 0, finish_reason: "stop", message }] } };
  }
  const base = { id: "chatcmpl-stub", object: "chat.completion.chunk", created, model };
  const chunks = [{ ...base, choices: [{ index: 0, delta: message, finish_reason: null }] },
    { ...base, choices: [{ index: 0, delta: {}, finish_reason: "stop" }] }, { ...base, choices: [], usage: USAGE }];
  return { type: "text/event-stream", body: `${chunks.map((chunk) => `data: ${JSON.stringify(chunk)}\n\n`).join("")}data: [DONE]\n\n` };
}

function answerFor(messages, queued) {
  const system = messages.filter((message) => message.role === "system").map((message) => textOf(message.content)).join(" ");
  const user = textOf([...messages].reverse().find((message) => message.role === "user")?.content);
  if (isGeneration(system)) {
    return { kind: "generate", refusedBefore: user.includes("your_last_answer_was_refused"),
      text: generationAnswer(user, queued.shift() ?? "valid") };
  }
  if (system.includes('"cited"') && `${system} ${user}`.includes(NO_BRIEF)) return { kind: "compose", text: "No brief today." };
  const brief = briefAnswer(messages);
  return brief === null ? { kind: "other", text: "Stub answer." } : { kind: "compose", text: brief };
}

export function startBriefModel({ port = 0, host = "127.0.0.1" } = {}) {
  const calls = [];
  const queued = [];
  const server = createServer(async (request, response) => {
    const path = new URL(request.url ?? "/", "http://stub").pathname.replace(/\/$/, "");
    if (request.method === "GET" && path.endsWith("/models")) {
      return send(response, 200, { object: "list", data: [{ id: BRIEF_MODEL, object: "model", owned_by: "stub" }] });
    }
    if (request.method === "GET" && path === "/__stub/calls") return send(response, 200, { calls });
    let text = "";
    for await (const chunk of request) text += chunk;
    if (request.method === "POST" && path === "/__stub/script") {
      let answers = [];
      try {
        answers = JSON.parse(text || "{}").answers ?? [];
      } catch {
        return send(response, 400, { error: { message: "The body is not JSON." } });
      }
      queued.splice(0, queued.length, ...answers);
      return send(response, 200, { queued });
    }
    if (request.method !== "POST" || !path.endsWith("/chat/completions")) {
      return send(response, 404, { error: { message: `The stub has no ${request.method} ${path}.` } });
    }
    let body = {};
    try {
      body = JSON.parse(text || "{}");
    } catch {
      return send(response, 400, { error: { message: "The body is not JSON." } });
    }
    const answered = answerFor(Array.isArray(body.messages) ? body.messages : [], queued);
    // What the model was sent, so a spec can check it never saw a value that was to be masked.
    const sent = (Array.isArray(body.messages) ? body.messages : []).map((message) => textOf(message.content)).join("\n");
    calls.push({ model: body.model, kind: answered.kind, refusedBefore: answered.refusedBefore ?? false,
      at: new Date().toISOString(), sent: sent.slice(-4000) });
    const answer = completion(body, answered.text);
    return send(response, 200, answer.body, answer.type);
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, host, () => {
      const { port: bound } = server.address();
      const script = (answers) => queued.splice(0, queued.length, ...answers);
      resolve({ url: `http://${host}:${bound}`, calls, script, close: () => new Promise((done) => server.close(() => done())) });
    });
  });
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const argument = (name, fallback) => {
    const at = process.argv.indexOf(name);
    return at >= 0 ? process.argv[at + 1] : fallback;
  };
  const stub = await startBriefModel({ port: Number(argument("--port", "18663")), host: argument("--host", "127.0.0.1") });
  console.log(`brief model stub: ${stub.url}`);
}
