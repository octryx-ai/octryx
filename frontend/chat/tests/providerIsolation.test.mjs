import assert from "node:assert/strict";
import { test } from "node:test";
import { fileURLToPath } from "node:url";
import { build } from "vite";

const products = ["jira", "confluence", "servicenow"];

for (const selection of ["none", ...products]) {
  test(`the production UI for ${selection} excludes inactive product defaults`, async () => {
    const previous = process.env.OCTRYX_PROVIDERS;
    process.env.OCTRYX_PROVIDERS = selection;
    try {
      const result = await build({
        root: fileURLToPath(new URL("../", import.meta.url)),
        logLevel: "error",
        build: { write: false, emptyOutDir: false },
      });
      const output = [result].flat().flatMap((bundle) => bundle.output);
      const leaks = new Set();
      const names = new Set();
      for (const part of output) {
        if (part.type === "chunk") {
          for (const id of Object.keys(part.modules)) {
            const pack = id.match(
              /\/src\/(?:(?:admin|chat|features)\/)?providers\/([^/]+)\//,
            )?.[1];
            if (
              pack &&
              pack !== selection &&
              !(
                pack === "atlassian" &&
                ["confluence", "jira"].includes(selection)
              )
            ) {
              leaks.add(id);
            }
          }
        }
        if (!/\.(js|html|css|json)$/.test(part.fileName)) continue;
        const text = part.type === "chunk" ? part.code : part.source;
        for (const product of products) {
          if (String(text).toLowerCase().includes(product)) names.add(product);
        }
      }
      for (const entry of ["index.html", "m/index.html"]) {
        assert.ok(
          output.some((part) => part.fileName === entry),
          entry,
        );
      }
      assert.deepEqual([...leaks], []);
      assert.deepEqual([...names], selection === "none" ? [] : [selection]);
    } finally {
      if (previous === undefined) delete process.env.OCTRYX_PROVIDERS;
      else process.env.OCTRYX_PROVIDERS = previous;
    }
  });
}
