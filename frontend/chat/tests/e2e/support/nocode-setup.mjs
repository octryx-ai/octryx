// The no-code acceptance's setup, as an installation admin does it through the admin API before the people work
// in the browser: a Workspace with its people and roles, its Jira connection, and (when the stack has no model
// route of its own) a model the platform's Compose step may use. Every call names the route it uses.
import { expect, request as playwrightRequest } from "@playwright/test";

import { BRIEF_MODEL } from "./brief-model-stub.mjs";
import { JIRA_PROJECT, JIRA_SECRET, JIRA_USER } from "./jira-mock.mjs";

const PANEL = "/admin/chat/api/panel";

// A JSON client signed in as one person (bearer token from the sign-in route, like any API client).
export async function apiAs(baseURL, username, password) {
  const anonymous = await playwrightRequest.newContext({ baseURL });
  const login = await anonymous.post("/api/v1/auth/login", { form: { username, password } });
  expect(login.status(), `sign-in of ${username}`).toBe(200);
  const token = (await login.json()).access_token;
  await anonymous.dispose();
  const context = await playwrightRequest.newContext({
    baseURL, extraHTTPHeaders: { Authorization: `Bearer ${token}`, Origin: new URL(baseURL).origin },
  });
  const call = async (method, path, body) => {
    const response = await context.fetch(path, { method, ...(body === undefined ? {} : { data: body }) });
    const text = await response.text();
    let json = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      json = null;
    }
    return { status: response.status(), json, text: text.slice(0, 600) };
  };
  const ok = async (method, path, body) => {
    const answer = await call(method, path, body);
    expect(answer.status, `${method} ${path}: ${answer.text}`).toBeLessThan(300);
    return answer.json;
  };
  return { call, ok, dispose: () => context.dispose() };
}

const secret = () => `Nc-${Math.random().toString(36).slice(2)}-${Date.now().toString(36)}`;

// People of the acceptance: platform role and Workspace role each. "reviewer" is a second installation admin
// who is also a Workspace admin (it lists the Workflows; "wsadmin" is the four-eyes second person).
export const PEOPLE = {
  author: { platform: ["viewer"], workspace: "member" },
  viewer: { platform: ["viewer"], workspace: "viewer" },
  wsadmin: { platform: ["viewer"], workspace: "admin" },
  reviewer: { platform: ["admin"], workspace: "admin" },
};

export async function createPeople(admin, nonce) {
  const people = {};
  for (const [key, spec] of Object.entries(PEOPLE)) {
    const username = `nc-${key}-${nonce}`;
    const password = secret();
    const created = await admin.ok("POST", `${PANEL}/users`, {
      username, email: `${username}@octryx.test`, password, display_name: `Flows ${key}`, roles: spec.platform,
    });
    people[key] = { username, password, id: created.id ?? created.user?.id, workspaceRole: spec.workspace };
  }
  return people;
}

export async function createWorkspace(admin, name, people, adminId) {
  const project = await admin.ok("POST", "/api/v1/projects", { name, description: "No-code acceptance" });
  const access = (await admin.ok("GET", `${PANEL}/projects/${project.id}/access`)) ?? {};
  const assignments = [
    ...(access.assignments ?? []).filter((entry) => entry.user_id !== adminId)
      .map((entry) => ({ user_id: entry.user_id, project_roles: entry.project_roles ?? [] })),
    { user_id: adminId, project_roles: ["admin"] },
    ...Object.values(people).map((person) => ({ user_id: person.id, project_roles: [person.workspaceRole] })),
  ];
  await admin.ok("PUT", `${PANEL}/projects/${project.id}/access`, {
    assignments, group_assignments: access.group_assignments ?? [], role_assignments: access.role_assignments ?? [],
  });
  // Compose sends the gathered items to a model: the Workspace's data class decides which model may read them.
  await admin.ok("PUT", `/api/v1/workspaces/${project.id}/data-classification`, { classification: "internal" });
  return project.id;
}

// The Workspace's own Jira connection (Workspace settings › Connectors in the admin UI does the same calls).
export async function connectJira(admin, workspaceId, jiraUrl) {
  await admin.ok("PUT", `${PANEL}/projects/${workspaceId}/connectors/jira/connection`, {
    source: "workspace", jira_url: jiraUrl, jira_auth_mode: "basic", jira_username: JIRA_USER,
    jira_password: JIRA_SECRET,
  });
  await admin.ok("PUT", `${PANEL}/projects/${workspaceId}/connectors/jira`, {
    is_active: true, limits: { jira_allowed_projects: [JIRA_PROJECT] },
  });
}

// A model route to the scripted model, for a stack without one (the e2e server has no bundled LiteLLM): a gateway
// provider on the stub's OpenAI-compatible address, its catalog synced and cleared, the model first in the order.
export async function registerBriefModel(admin, stubUrl) {
  const gateway = {
    host_allowlist: ["127.0.0.1"], tls: { mode: "plaintext_loopback" }, proxy: { mode: "direct" },
    probe_contract: { models_path: "/models", response_shape: "openai_model_list", model_group_field: "id" },
    content_logging: {
      mode: "no_content_retention", prompt_retention: "disabled", response_retention: "disabled",
      key_metadata_retention: "disabled", header_retention: "disabled", success_callbacks: [], failure_callbacks: [],
      attestation_reference: "e2e-brief-model-stub", attested_on: "2026-11-30", verified_against: "declared_configuration",
    },
    aliases: {
      [BRIEF_MODEL]: {
        model_group: BRIEF_MODEL, context_limit: 200_000, data_policy_class: "internal", capabilities: { tools: false },
        served_model_ids: [BRIEF_MODEL], cost: { source: "catalog_pricing", input_per_million_usd: 1, output_per_million_usd: 2 },
      },
    },
  };
  const provider = await admin.ok("POST", "/api/v1/providers", {
    driver: "litellm_gateway", name: `brief-stub-${Date.now().toString(36)}`, display_name: "Brief stub (e2e)",
    endpoint_url: `${stubUrl}/v1`, auth_mode: "api_key", api_key: "sk-e2e-stub", is_global: true,
    config_json: { litellm_gateway: gateway },
  });
  const synced = await admin.ok("POST", `/api/v1/providers/${provider.id}/models/sync`);
  const models = await admin.ok("GET", `/api/v1/providers/${provider.id}/models`);
  const model = (Array.isArray(models) ? models : models?.models ?? []).find((item) => item.model_id === BRIEF_MODEL);
  expect(model?.id, `the stub model is synced: ${JSON.stringify({ synced, models }).slice(0, 800)}`).toBeTruthy();
  // A synced model has no clearance yet; Admin › Models clears it for the data class it may read.
  const cleared = await admin.ok("PATCH", `/api/v1/admin/model-catalog/models/${model.id}`, { cleared_up_to: "internal" });
  await admin.ok("PUT", "/api/v1/admin/model-selection/order", { models: [cleared.catalog_key], fallback: "next" });
}

// A browser of its own for one person, signed in through the sign-in page (never the project's saved admin login).
export async function signIn(browser, baseURL, person) {
  const context = await browser.newContext({ baseURL, viewport: { width: 1440, height: 900 },
    storageState: { cookies: [], origins: [] } });
  context.setDefaultTimeout(30_000);
  const page = await context.newPage();
  await page.goto("/chat", { waitUntil: "domcontentloaded" });
  await page.locator('input[name="username"]').fill(person.username);
  await page.locator('input[name="password"]').fill(person.password);
  await page.getByRole("button", { name: "Sign in" }).click();
  await expect(page.getByRole("button", { name: "Work", exact: true }).or(page.getByText("Chats", { exact: true })).first())
    .toBeVisible({ timeout: 30_000 });
  return page;
}
