// A Bot Framework stand-in for the no-code acceptance: the connector API the platform's Teams bot posts to (a new
// channel thread for a brief, an activity in a conversation for a reply), every request recorded. The bot runs in its
// development mode (no Azure token); the spec plays the Teams channel's own message with `channelMessage`.
//
//   node tests/e2e/support/teams-mock.mjs --port 18665 [--host 0.0.0.0]   (standalone, e.g. in a compose pod)
//   import { startTeamsMock } from "./support/teams-mock.mjs"             (in-process, from a spec)
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

export const BOT_ID = "28:octryx-e2e-bot";
export const TENANT = "tenant-e2e";
export const TEAM = { id: "19:team-e2e@thread.tacv2", name: "Delivery" };

function send(response, status, body) {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(body));
}

// A channel message to the bot, as Teams delivers it: the conversation reference comes from here.
export function channelMessage({ serviceUrl, sender, channel, text }) {
  const mention = "<at>Octryx</at>";
  return {
    type: "message", id: `msg-${Date.now()}`, timestamp: new Date().toISOString(), serviceUrl, channelId: "msteams",
    from: { id: sender, name: sender }, recipient: { id: BOT_ID, name: "Octryx" },
    conversation: { id: `${channel.id};messageid=${Date.now()}`, conversationType: "channel", isGroup: true },
    text: `${mention} ${text}`, entities: [{ type: "mention", text: mention, mentioned: { id: BOT_ID, name: "Octryx" } }],
    channelData: { tenant: { id: TENANT }, team: TEAM, channel },
  };
}

export function startTeamsMock({ port = 0, host = "127.0.0.1" } = {}) {
  const requests = [];
  const server = createServer(async (request, response) => {
    const path = new URL(request.url ?? "/", "http://mock").pathname;
    if (request.method === "GET" && path === "/__mock/requests") return send(response, 200, { requests });
    let text = "";
    for await (const chunk of request) text += chunk;
    let body = {};
    try {
      body = text ? JSON.parse(text) : {};
    } catch {
      return send(response, 400, { error: { message: "The body is not JSON." } });
    }
    if (request.method !== "POST" || !path.startsWith("/v3/conversations")) {
      return send(response, 404, { error: { message: `The mock has no ${request.method} ${path}.` } });
    }
    // A brief opens a thread (POST /v3/conversations); a reply is an activity in its conversation.
    const kind = path === "/v3/conversations" ? "thread" : "reply";
    const message = kind === "thread" ? body.activity?.text : body.text;
    requests.push({ kind, path, channel: body.channelData?.channel?.id ?? null, text: String(message ?? ""),
      bearer: Boolean(request.headers.authorization) });
    return send(response, 201, { id: `${kind}-${requests.length}`, activityId: `activity-${requests.length}` });
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, host, () => {
      const { port: bound } = server.address();
      resolve({ url: `http://${host}:${bound}`, requests, close: () => new Promise((done) => server.close(() => done())) });
    });
  });
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const argument = (name, fallback) => {
    const at = process.argv.indexOf(name);
    return at >= 0 ? process.argv[at + 1] : fallback;
  };
  const mock = await startTeamsMock({ port: Number(argument("--port", "18665")), host: argument("--host", "127.0.0.1") });
  console.log(`teams mock: ${mock.url}`);
}
