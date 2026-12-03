// A Jira stand-in for the no-code acceptance: answers the searches the platform's Jira connector makes
// (Server/DC: GET /rest/api/{3,2}/search; Cloud: POST /rest/api/3/search/jql) with a few fixed issues of one
// project, and records every request so a spec can prove the platform read it. A spec moves an issue the way someone
// in Jira would (POST /__mock/issues/<key> {"status"}): its status changes and it was updated just now.
//
//   node tests/e2e/support/jira-mock.mjs --port 18665 [--host 127.0.0.1]   (standalone, e.g. in a compose pod)
//   import { startJiraMock } from "./support/jira-mock.mjs"                  (in-process, from a spec)
import { createServer } from "node:http";
import { pathToFileURL } from "node:url";

export const JIRA_PROJECT = "OPS";
export const JIRA_USER = "flows-reader";
export const JIRA_SECRET = "jira-mock-secret";

const HOUR = 3_600_000;
// Fixed at start: a sync that reads an issue twice sees the same `updated` unless the issue was moved.
const STARTED = Date.now();
const ISSUES = [
  { key: "OPS-101", summary: "Checkout times out for card payments", status: "Blocked", type: "Bug",
    assignee: "Payments team", ago: 3 },
  { key: "OPS-102", summary: "Release 4.2 deployed to production", status: "Done", type: "Task",
    assignee: "Release team", ago: 10 },
  { key: "OPS-103", summary: "Plan the invoice export for today", status: "In Progress", type: "Story",
    assignee: "Billing team", ago: 20 },
];

export const JIRA_KEYS = ISSUES.map((issue) => issue.key);

const jiraTime = (moment) => new Date(moment).toISOString().replace("Z", "+0000");

function issue(entry) {
  const person = (name) => ({ displayName: name, name: name.toLowerCase().replace(" ", ".") });
  return {
    id: String(10_000 + Number(entry.key.split("-")[1])),
    key: entry.key,
    fields: {
      summary: entry.summary, status: { name: entry.status }, issuetype: { name: entry.type },
      assignee: person(entry.assignee), reporter: person("Support desk"), creator: person("Support desk"),
      priority: { name: entry.status === "Blocked" ? "High" : "Medium" }, project: { key: JIRA_PROJECT },
      created: jiraTime(STARTED - (entry.ago + 48) * HOUR), updated: jiraTime(entry.movedAt ?? STARTED - entry.ago * HOUR),
    },
  };
}

function authorized(request) {
  const expected = `Basic ${Buffer.from(`${JIRA_USER}:${JIRA_SECRET}`).toString("base64")}`;
  return request.headers.authorization === expected;
}

// Only the project clause decides: the platform writes `project = "OPS"` (a flow's read) or `project in (OPS)` (the
// intake) into every JQL it sends.
function matching(jql) {
  const project = /project\s*(?:=|in\s*\()\s*"?([A-Z][A-Z0-9_]*)"?/.exec(jql ?? "")?.[1];
  return project === JIRA_PROJECT ? ISSUES.map((entry) => issue(entry)) : [];
}

function send(response, status, body) {
  response.writeHead(status, { "Content-Type": "application/json" });
  response.end(JSON.stringify(body));
}

async function bodyOf(request) {
  let text = "";
  for await (const chunk of request) text += chunk;
  try {
    return text ? JSON.parse(text) : {};
  } catch {
    return {};
  }
}

export function startJiraMock({ port = 0, host = "127.0.0.1" } = {}) {
  const requests = [];
  const server = createServer(async (request, response) => {
    const url = new URL(request.url ?? "/", "http://mock");
    const body = request.method === "POST" ? await bodyOf(request) : {};
    const jql = url.searchParams.get("jql") ?? body.jql ?? "";
    requests.push({ method: request.method, path: url.pathname, jql });
    if (url.pathname === "/__mock/requests") return send(response, 200, { requests });
    const moved = /^\/__mock\/issues\/([A-Z]+-\d+)$/.exec(url.pathname);
    if (moved && request.method === "POST") {
      const entry = ISSUES.find((item) => item.key === moved[1]);
      if (!entry || !body.status) return send(response, 404, { errorMessages: [`No issue ${moved[1]} to move.`] });
      Object.assign(entry, { status: String(body.status), movedAt: Date.now() });
      return send(response, 200, issue(entry));
    }
    if (!authorized(request)) return send(response, 401, { errorMessages: ["Not signed in."] });
    if (request.method === "GET" && /^\/rest\/api\/[23]\/search$/.test(url.pathname)) {
      const issues = matching(jql);
      return send(response, 200, { startAt: 0, maxResults: issues.length, total: issues.length, issues });
    }
    if (request.method === "POST" && url.pathname === "/rest/api/3/search/jql") {
      return send(response, 200, { issues: matching(jql), isLast: true });
    }
    return send(response, 404, { errorMessages: [`The mock has no ${request.method} ${url.pathname}.`] });
  });
  return new Promise((resolve, reject) => {
    server.once("error", reject);
    server.listen(port, host, () => {
      const { port: bound } = server.address();
      resolve({
        url: `http://${host}:${bound}`, requests,
        close: () => new Promise((done) => server.close(() => done())),
      });
    });
  });
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) {
  const argument = (name, fallback) => {
    const at = process.argv.indexOf(name);
    return at >= 0 ? process.argv[at + 1] : fallback;
  };
  const mock = await startJiraMock({ port: Number(argument("--port", "18665")), host: argument("--host", "127.0.0.1") });
  console.log(`jira mock: ${mock.url} (project ${JIRA_PROJECT}, ${ISSUES.length} issues)`);
}
