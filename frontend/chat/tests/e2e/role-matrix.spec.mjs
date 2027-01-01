import { expect, test } from "@playwright/test";

import { ensureSignedIn, password as adminPassword, username as adminName } from "./helpers.mjs";
import { apiAs } from "./support/nocode-setup.mjs";
import { createRoleMatrix, openAs, removeRoleMatrix, sessionAs } from "./support/role-matrix-setup.mjs";

// Who sees and opens what: real accounts with real roles against the running server, nothing mocked. The menus are
// presentation, so each refused page is also asked for by its address and by its API route.
const PANEL = "/admin/chat/api/panel";
const VIEWPORTS = [
  { label: "desktop", phone: false, size: { width: 1440, height: 900 } },
  { label: "phone", phone: true, size: { width: 390, height: 844 } },
];
const EVERYONE = ["Chat", "Knowledge", "Work", "Agents"];
const PLATFORM_ADMIN_ONLY = ["Operations", "Admin"];
const READER_PAGES = ["Work items", "Plans", "Runs", "Epics", "Flows", "Repositories", "Code map"];
const MANAGER_PAGES = ["Coding sessions", "Coding rules", "Intake"];

// A trace would keep the sign-in requests and their tokens on disk.
test.use({ trace: "off" });

const made = {};
let admin;

test.beforeAll(async ({ baseURL }) => {
  admin = await apiAs(baseURL, adminName, adminPassword);
  await createRoleMatrix(admin, made);
});

test.afterAll(async () => {
  if (!admin) return;
  try {
    await removeRoleMatrix(admin, made);
  } finally {
    await admin.dispose();
  }
});

const address = (query = "") => `/chat?${query ? `${query}&` : ""}workspace_id=${made.workspace.id}`;
const button = (scope, name) => scope.getByRole("button", { name, exact: true });

// The menu of the areas: the rail, or on a phone the compact menu (opened).
async function areaMenu(page, phone) {
  if (!phone) return page.getByRole("navigation", { name: "Workspace areas" });
  const menu = page.getByRole("navigation", { name: "Workspace navigation" });
  if (!(await menu.isVisible())) await page.locator("summary[aria-label^='Navigation menu']").click();
  return menu;
}

// Every area the role is offered: "All areas" in the header, or the compact menu.
async function allAreas(page, phone) {
  const menu = await areaMenu(page, phone);
  if (phone) return menu;
  const panel = menu.getByRole("dialog", { name: "All areas" });
  if (!(await panel.isVisible())) await menu.getByTestId("area-switcher").click();
  return panel;
}

async function expectCurrentArea(page, phone, name) {
  if (phone) await expect(page.locator(`summary[aria-label="Navigation menu: ${name}"]`)).toBeVisible();
  else await expect(button(await areaMenu(page, false), name)).toHaveAttribute("aria-current", "page");
}

async function expectAreas(page, phone, offered, withheld) {
  // The shell is there first, so a missing entry is a decision and not a page still loading.
  await expectCurrentArea(page, phone, "Chat");
  const menu = await allAreas(page, phone);
  for (const name of offered) await expect(button(menu, name)).toBeVisible();
  for (const name of withheld) await expect(button(menu, name)).toHaveCount(0);
}

async function asPerson(browser, baseURL, key, viewport, run) {
  const { context, page } = await openAs(browser, baseURL, made.people[key], viewport.size);
  try {
    await run(page);
  } finally {
    await context.close();
  }
}

async function asApi(browser, baseURL, key, run) {
  const api = await sessionAs(browser, baseURL, made.people[key]);
  try {
    await run(api);
  } finally {
    await api.dispose();
  }
}

for (const viewport of VIEWPORTS) {
  const { label, phone } = viewport;

  for (const key of ["viewer", "member", "wsadmin", "operator"]) {
    test(`${label}: ${key} is offered the areas and Work pages of the role`, async ({ browser, baseURL }) => {
      await asPerson(browser, baseURL, key, viewport, async (page) => {
        await page.goto(address());
        await expectAreas(page, phone, EVERYONE, PLATFORM_ADMIN_ONLY);
        await page.goto(address("workspace_home=1"));
        const home = page.getByTestId("workspace-home");
        await expect(home).toContainText(made.workspace.name);
        await expect(home.getByRole("link", { name: "Settings" })).toHaveCount(0);
        await expect(home.getByRole("link", { name: "Work items" })).toBeVisible();

        await page.goto(address("area=work&work_view=board"));
        await expect(page.getByRole("heading", { level: 1, name: "Work items" })).toBeVisible();
        const pages = phone ? await areaMenu(page, true) : page.getByRole("navigation", { name: "Work navigation" });
        for (const name of READER_PAGES) {
          if (phone || !["Repositories", "Code map"].includes(name)) await expect(button(pages, name)).toBeVisible();
          else await expect(button(pages, name)).toHaveCount(0);
        }
        for (const name of MANAGER_PAGES) {
          await expect(button(pages, name)).toHaveCount(key === "operator" && (phone || name === "Intake") ? 1 : 0);
        }
        if (!phone) {
          await page.goto(address("area=coding&coding_view=repositories"));
          if (key === "operator") {
            const coding = page.getByRole("navigation", { name: "Coding navigation" });
            for (const name of ["Coding sessions", "Coding rules", "Repositories", "Code map"]) await expect(button(coding, name)).toBeVisible();
            await expect(button(coding, "Work items")).toHaveCount(0);
          } else {
            await expect(page.getByRole("link", { name: "Code map", exact: true })).toBeVisible();
            await expect(page.locator('[data-entry="coding:rules"], [data-entry="coding:sessions"]')).toHaveCount(0);
          }
        }
      });
    });
  }

  test(`${label}: a member's link to a withheld page opens a permitted page or the refusal`, async ({ browser, baseURL }) => {
    await asPerson(browser, baseURL, "member", viewport, async (page) => {
      await page.goto(address("area=operations"));
      await expectCurrentArea(page, phone, "Chat");
      await expect(page.getByRole("textbox", { name: /Message Octryx/i })).toBeVisible();

      await page.goto(address("area=workflows&tab=workflowList"));
      await expectCurrentArea(page, phone, "Agents");
      await expect(page.locator("main.work-area").getByRole("heading", { level: 1 })).toBeVisible();
      await expect(page.locator(".admin-panel--workflows")).toHaveCount(0);

      await page.goto(address("area=work&work_view=intake"));
      await expect(page.getByRole("heading", { level: 1, name: "Work items" })).toBeVisible();
      await expect(page).toHaveURL(/work_view=board/);

      await page.goto(address("area=coding&coding_view=rules"));
      await expect(page.getByRole("heading", { level: 1, name: "Repositories" })).toBeVisible();

      // The Admin address keeps its page and shows the server's refusal instead of any account.
      await page.goto(address("area=admin&tab=users"));
      await expect(page.getByTestId("admin-tab-error")).toContainText("Permission required: users:read");
      await expect(page.getByLabel("Search users")).toHaveCount(0);
      await expect(page.getByText(made.people.viewer.username)).toHaveCount(0);
    });
  });

  test(`${label}: an operator's link opens a manager page, not Operations`, async ({ browser, baseURL }) => {
    await asPerson(browser, baseURL, "operator", viewport, async (page) => {
      await page.goto(address("area=coding&coding_view=rules"));
      await expect(page.getByRole("heading", { level: 1, name: "Coding rules" })).toBeVisible();
      await page.goto(address("area=operations"));
      await expectCurrentArea(page, phone, "Chat");
    });
  });

  test(`${label}: a platform admin reaches Operations and the accounts`, async ({ page }) => {
    await page.setViewportSize(viewport.size);
    await ensureSignedIn(page);
    await page.goto(address());
    await expectAreas(page, phone, [...EVERYONE, ...PLATFORM_ADMIN_ONLY], []);

    await button(await allAreas(page, phone), "Operations").click();
    await expectCurrentArea(page, phone, "Operations");
    await expect(page.locator(".admin-panel--operations").getByRole("heading", { level: 1 })).toBeVisible();

    await page.goto(address("area=admin&tab=users"));
    await expectCurrentArea(page, phone, "Admin");
    await page.getByLabel("Search users").fill(made.people.viewer.username);
    await expect(page.locator("strong", { hasText: made.people.viewer.username })).toBeVisible();
    await expect(page.getByTestId("admin-tab-error")).toHaveCount(0);
  });
}

for (const [key, status] of [["viewer", 403], ["member", 403], ["wsadmin", 200]]) {
  test(`Knowledge sources are ${status === 200 ? "offered to" : "withheld from"} the Workspace role of ${key}`, async ({ browser, baseURL }) => {
    await asPerson(browser, baseURL, key, VIEWPORTS[0], async (page) => {
      // The menu waits for this answer; only after it does a missing entry mean anything.
      const decided = page.waitForResponse((response) => response.url().includes("/emergency-stop/history"));
      await page.goto(address("area=knowledge"));
      expect((await decided).status()).toBe(status);
      const menu = page.locator(".admin-panel--knowledge .admin-panel__sidebar");
      await expect(button(menu, "Search")).toBeVisible();
      await expect(button(menu, "Sources")).toHaveCount(status === 200 ? 1 : 0);
      await expect(button(menu, "Memory")).toHaveCount(0);
    });
  });
}

test("a custom role opens exactly the admin page it grants", async ({ browser, baseURL }) => {
  await asPerson(browser, baseURL, "auditor", VIEWPORTS[0], async (page) => {
    await page.goto(address());
    await expectAreas(page, false, EVERYONE, PLATFORM_ADMIN_ONLY);
    await page.goto(address("area=admin&tab=users"));
    await page.getByLabel("Search users").fill(made.people.viewer.username);
    await expect(page.locator("strong", { hasText: made.people.viewer.username })).toBeVisible();
  });
  await asApi(browser, baseURL, "auditor", async (api) => {
    const accounts = await api.call("GET", `${PANEL}/users`);
    expect(accounts.status).toBe(200);
    expect(accounts.json.map((account) => account.id)).toContain(made.people.viewer.id);
    // The refusal names the missing permission: a blocked cross-site request answers 403 as well.
    const roles = await api.call("GET", `${PANEL}/roles`);
    expect(roles.status).toBe(403);
    expect(roles.text).toContain("Permission required: roles:read");
    // Reading accounts does not include changing them.
    const change = await api.call("PUT", `${PANEL}/users/${made.people.viewer.id}`, { display_name: "Role viewer" });
    expect(change.status).toBe(403);
    expect(change.text).toContain("Permission required: users:write");
  });
});

test("a person outside the Workspace never sees it", async ({ browser, baseURL }) => {
  await asPerson(browser, baseURL, "outsider", VIEWPORTS[0], async (page) => {
    await page.goto(address());
    await expectAreas(page, false, EVERYONE, PLATFORM_ADMIN_ONLY);
    await expect(page.getByTestId(`global-workspace-item-${made.workspace.id}`)).toHaveCount(0);
    await expect(page.getByText(made.workspace.name)).toHaveCount(0);
  });
  await asApi(browser, baseURL, "outsider", async (api) => {
    const listed = await api.call("GET", "/api/v1/projects");
    expect(listed.status).toBe(200);
    expect(listed.json.map((project) => project.id)).not.toContain(made.workspace.id);
  });
});

test("the server answers each role the same way the menus do", async ({ browser, baseURL }) => {
  const roles = `/api/v1/work-roles/workspaces/${made.workspace.id}`;
  for (const [key, workspaceRoles] of [["viewer", 403], ["member", 403], ["operator", 403], ["wsadmin", 200], ["outsider", 404]]) {
    await asApi(browser, baseURL, key, async (api) => {
      const accounts = await api.call("GET", `${PANEL}/users`);
      expect(accounts.status, `${key}: accounts`).toBe(403);
      expect(accounts.text, `${key}: accounts`).toContain("Permission required: users:read");
      expect((await api.call("GET", `${PANEL}/projects`)).status, `${key}: all Workspaces`).toBe(403);
      expect((await api.call("GET", roles)).status, `${key}: roles of the Workspace`).toBe(workspaceRoles);
    });
  }
});

test("a Workspace admin hands out and takes back a work role", async ({ browser, baseURL }) => {
  const roles = `/api/v1/work-roles/workspaces/${made.workspace.id}`;
  await asApi(browser, baseURL, "wsadmin", async (owner) => {
    const page = await owner.call("GET", roles);
    expect(page.status).toBe(200);
    expect(page.json.roles.map((entry) => entry.id), "the Workspace's own role").toContain(made.workRole.id);
    const body = { role_id: made.workRole.id, subject: { kind: "user", user_id: made.people.member.id } };
    await asApi(browser, baseURL, "member", async (member) => {
      expect((await member.call("POST", `${roles}/assignments`, body)).status, "a member assigns itself").toBe(403);

      const given = await owner.call("POST", `${roles}/assignments`, body);
      expect(given.status).toBe(201);
      expect((await member.call("GET", roles)).status, "with the role").toBe(200);

      const revoked = await owner.call("PATCH", `${roles}/assignments/${given.json.id}`,
        { is_active: false, expected_version: given.json.version });
      expect(revoked.status).toBe(200);
      expect((await member.call("GET", roles)).status, "after it was taken back").toBe(403);
      expect((await member.call("POST", `${roles}/assignments`, body)).status, "assigning after that").toBe(403);
    });
  });
});

for (const key of ["viewer", "member", "wsadmin"]) {
  test(`the ${key} workspace role cannot inspect platform setup or runner availability`, async ({ browser, baseURL }) => {
    await asPerson(browser, baseURL, key, VIEWPORTS[0], async (page) => {
      const status = await page.request.get("/api/v1/admin/setup/onboarding?workspace_id=" + made.workspace.id);
      expect(status.status()).toBe(403);
      await page.goto(address("area=help&tab=setup"));
      const guide = page.getByTestId("setup-guide");
      await expect(guide.locator('[data-step="agents"]')).toHaveAttribute("data-status", "unknown");
      await expect(guide.getByRole("link", { name: "Start a chat" })).toHaveCount(0);
    });
  });
}
