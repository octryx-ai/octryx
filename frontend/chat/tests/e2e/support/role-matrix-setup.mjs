// People, a platform role and a Workspace for the role matrix, made and removed through the admin API.
// Passwords are random, live only in this process and never reach a message: failures name the route and status only.
import { randomUUID } from "node:crypto";

import { expect } from "@playwright/test";

const PANEL = "/admin/chat/api/panel";
const WORK_ROLES = "/api/v1/work-roles";
// Said out loud everywhere: a context without it, a request context too, starts with the project's saved admin login.
const SIGNED_OUT = { cookies: [], origins: [] };

// `platform` is the account's role, `workspace` its role in the test Workspace (null: no member). "auditor" holds a
// custom platform role that grants the sign-in every account needs and one admin read, nothing else.
export const ROLE_PEOPLE = {
  viewer: { platform: "viewer", workspace: "viewer" },
  member: { platform: "viewer", workspace: "member" },
  wsadmin: { platform: "viewer", workspace: "admin" },
  operator: { platform: "operator", workspace: "member" },
  auditor: { platform: "custom", workspace: "member" },
  outsider: { platform: "viewer", workspace: null },
};

async function done(api, method, path, body) {
  const answer = await api.call(method, path, body);
  expect(answer.status, `${method} ${path}`).toBeLessThan(300);
  return answer.json;
}

// Fills `made` step by step, so a setup that stops half way is still cleaned up.
export async function createRoleMatrix(admin, made) {
  const nonce = randomUUID().slice(0, 8);
  made.people = {};
  made.role = await done(admin, "POST", `${PANEL}/roles`, {
    name: `e2e-auditor-${nonce}`, description: "Role matrix acceptance",
    permissions: [{ resource: "auth", action: "login" }, { resource: "users", action: "read" }],
  });
  for (const [key, spec] of Object.entries(ROLE_PEOPLE)) {
    const username = `e2e-${key}-${nonce}`;
    const password = `${randomUUID()}-Aa1`;
    const created = await done(admin, "POST", `${PANEL}/users`, {
      username, email: `${username}@example.test`, password, display_name: `Role ${key}`,
      roles: [spec.platform === "custom" ? made.role.name : spec.platform],
    });
    made.people[key] = { id: created.id, username, password };
  }
  const name = `E2E roles ${nonce}`;
  const project = await done(admin, "POST", "/api/v1/projects", { name, description: "Role matrix acceptance" });
  made.workspace = { id: project.id, name };
  const access = await done(admin, "GET", `${PANEL}/projects/${project.id}/access`);
  const members = Object.entries(ROLE_PEOPLE).filter(([, spec]) => spec.workspace)
    .map(([key, spec]) => ({ user_id: made.people[key].id, project_roles: [spec.workspace] }));
  await done(admin, "PUT", `${PANEL}/projects/${project.id}/access`, {
    assignments: [
      ...access.assignments.map((entry) => ({ user_id: entry.user_id, project_roles: entry.project_roles })), ...members,
    ],
    group_assignments: access.group_assignments, role_assignments: access.role_assignments,
  });
  // The Workspace's own work role: the built-in ones come from the migration, which the e2e server's database skips.
  // The right to assign roles hangs on the function's key, so this role carries it like the built-in admin role.
  made.workFunction = await done(admin, "POST", `${WORK_ROLES}/functions`, {
    workspace_id: project.id, key: "assign_roles", name: "Assign roles (e2e)", tools: [],
  });
  made.workRole = await done(admin, "POST", `${WORK_ROLES}/roles`, {
    workspace_id: project.id, key: "e2e_role_assigner", name: "Role assigner (e2e)", function_keys: ["assign_roles"],
  });
}

// Every step is tried; what could not be removed fails the run by route. The API has no hard delete for a person or a
// Workspace: the account is deactivated (its sign-ins end) and the Workspace soft-deleted.
export async function removeRoleMatrix(admin, made) {
  const failed = [];
  const attempt = async (method, path, body) => {
    const status = await admin.call(method, path, body).then((answer) => answer.status, () => 0);
    if (status < 200 || status >= 300) failed.push(`${method} ${path}: ${status}`);
  };
  if (made.workRole) {
    // A test that stopped half way leaves its assignment active, and a role in use cannot be deleted.
    const roles = `${WORK_ROLES}/workspaces/${made.workspace.id}`;
    const page = await admin.call("GET", roles).then((answer) => answer.json, () => null);
    for (const entry of page?.assignments ?? []) {
      if (entry.is_active && entry.role_id === made.workRole.id) {
        await attempt("PATCH", `${roles}/assignments/${entry.id}`, { is_active: false, expected_version: entry.version });
      }
    }
    await attempt("DELETE", `${WORK_ROLES}/roles/${made.workRole.id}`);
  }
  if (made.workFunction) await attempt("DELETE", `${WORK_ROLES}/functions/${made.workFunction.id}`);
  if (made.workspace) await attempt("DELETE", `/api/v1/projects/${made.workspace.id}`);
  // A role still held by somebody cannot be deleted.
  if (made.people?.auditor) await attempt("PUT", `${PANEL}/users/${made.people.auditor.id}`, { roles: ["viewer"] });
  for (const person of Object.values(made.people ?? {})) await attempt("DELETE", `${PANEL}/users/${person.id}`);
  if (made.role) await attempt("DELETE", `${PANEL}/roles/${made.role.id}`);
  expect(failed, "clean-up of the role matrix").toEqual([]);
}

// The sign-in form is posted as the login page does, not typed: a failed `fill` would print the password in its call log.
async function signIn(request, baseURL, person) {
  const answer = await request.post("/chat/login", {
    form: { username: person.username, password: person.password }, headers: { Origin: new URL(baseURL).origin },
    maxRedirects: 0,
  });
  expect(answer.status(), "browser sign-in").toBe(303);
}

// A browser context of its own per person.
export async function openAs(browser, baseURL, person, viewport) {
  const context = await browser.newContext({ baseURL, viewport, storageState: SIGNED_OUT });
  try {
    await signIn(context.request, baseURL, person);
    return { context, page: await context.newPage() };
  } catch (error) {
    await context.close();
    throw error;
  }
}

// Use the browser's cookie rules, including Secure cookies on loopback, for the API checks too.
export async function sessionAs(browser, baseURL, person) {
  const browserContext = await browser.newContext({ baseURL, storageState: SIGNED_OUT });
  const call = async (page, method, path, body) => {
    const { status, text } = await page.evaluate(async ({ method, path, body }) => {
      const response = await fetch(path, {
        method, mode: "same-origin", redirect: "error",
        ...(body === undefined ? {} : { headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }),
      });
      return { status: response.status, text: await response.text() };
    }, { method, path, body });
    let json = null;
    try {
      json = JSON.parse(text);
    } catch {
      // An empty or non-JSON answer: the status and the text say what it was.
    }
    return { status, json, text };
  };
  try {
    const page = await browserContext.newPage();
    await page.goto("/chat/login");
    await signIn(browserContext.request, baseURL, person);
    // Every answer after this one is worth something only if it was given to this person.
    expect((await call(page, "GET", "/api/v1/auth/me")).json?.id, "the session's own account").toBe(person.id);
    return { call: call.bind(null, page), dispose: () => browserContext.close() };
  } catch (error) {
    await browserContext.close();
    throw error;
  }
}
