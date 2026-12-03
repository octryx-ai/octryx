import { defineConfig, devices } from "@playwright/test";

const isCi = Boolean(process.env.CI);
// Defaults to the local admin server. A worktree without its own backend venv
// can point the harness at an already running instance on another port.
const baseURL = process.env.OCTRYX_E2E_BASE_URL ?? "http://127.0.0.1:8000";
// The no-code acceptance's Jira mock listens on this loopback port in the spec; the server admits exactly this one
// address (a development-only exemption, backend/app/loopback_stub_policy.py).
process.env.OCTRYX_E2E_JIRA_PORT ??= String(Number(process.env.OCTRYX_E2E_PORT || new URL(baseURL).port || 8000) + 1);

const ACCEPTANCE = /nocode-daily-brief\.spec\.mjs/;
// Needs the background workers (trigger dispatcher, run queue) this server runs without: a stack that has them says
// so (the compose acceptance harness), and only then is the project there.
const TRIGGERS = /flow-triggers\.spec\.mjs/;
const triggers = process.env.OCTRYX_E2E_BACKGROUND_WORKERS === "1"
  ? [{ name: "triggers", testMatch: TRIGGERS, use: { ...devices["Desktop Chrome"] } }] : [];
// The shared mailbox acceptance needs a mail server and the mail bridge beside the stack (the harness's MAIL=1).
const MAIL = /mail-inbox\.spec\.mjs/;
const mail = process.env.OCTRYX_E2E_BACKGROUND_WORKERS === "1" && process.env.OCTRYX_E2E_MAIL === "1"
  ? [{ name: "mail", testMatch: MAIL, use: { ...devices["Desktop Chrome"] } }] : [];

// Needs an instance that loads the German named-entity model (OCTRYX_NER_LANGUAGES=de): the harness says so.
const NER = /content-ner\.spec\.mjs/;
const ner = process.env.OCTRYX_E2E_NER === "1" ? [{ name: "ner", testMatch: NER, use: { ...devices["Desktop Chrome"] } }] : [];

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: false,
  timeout: 120_000,
  expect: {
    // On a busy machine the first page load can take longer than 5 s (the chat bootstrap request is still in
    // flight). A longer wait, not a weaker check.
    timeout: 15_000,
  },
  reporter: "list",
  retries: 1,
  use: {
    baseURL,
    trace: "on-first-retry",
    screenshot: "only-on-failure",
    video: "retain-on-failure",
  },
  projects: [
    {
      name: "setup",
      testMatch: /auth\.setup\.mjs/,
    },
    {
      name: "chromium",
      dependencies: ["setup"],
      testIgnore: [ACCEPTANCE, TRIGGERS, NER, MAIL],
      use: {
        ...devices["Desktop Chrome"],
        storageState: "./tests/e2e/.auth/admin.json",
      },
    },
    // After every other spec, alone: its people, Workspace and runs would lock the e2e server's SQLite for the specs
    // beside it. It signs its people in itself (no saved login).
    {
      name: "acceptance",
      dependencies: ["chromium"],
      testMatch: ACCEPTANCE,
      use: { ...devices["Desktop Chrome"] },
    },
    ...triggers,
    ...ner,
    ...mail,
  ],
  webServer: {
    command: "./scripts/run-admin-e2e-server.sh",
    url: `${baseURL}/admin/login`,
    reuseExistingServer: !isCi,
    timeout: 120_000,
    // The no-code acceptance's stand-ins, each a development-only exception the server refuses outside loopback
    // development: the Jira mock's address, and its Teams bot in development mode (no Azure token) whose channel
    // messages the spec plays unsigned.
    env: {
      OCTRYX_SOURCE_SYNC_ALLOW_LOOPBACK_HOSTS: `127.0.0.1:${process.env.OCTRYX_E2E_JIRA_PORT}`,
      DEBUG: "true",
      OCTRYX_CHANNEL_WEBHOOK_DEV_UNAUTHENTICATED: "true",
    },
  },
});
