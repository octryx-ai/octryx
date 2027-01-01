// Concept "Ein Seitenaufbau": one page header for every page. Title and one purpose sentence on the
// left; on the right always Workspace switch, neutral actions, the one primary action, then "?".
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";
import { createElement } from "react";
import TestRenderer from "react-test-renderer";

import { PageHeader } from "../../src/layout/PageHeader.ts";

const { act } = TestRenderer;
globalThis.IS_REACT_ACT_ENVIRONMENT = true;

test("the right side keeps its order: switch, neutral actions, primary, help", () => {
  let view;
  act(() => {
    view = TestRenderer.create(createElement(PageHeader, {
      eyebrow: "Work · Plan", title: "Work items", purpose: "The Workspace's work items.",
      workspace: createElement("select", { "data-k": "switch" }),
      secondary: createElement("button", { "data-k": "refresh" }, "Refresh"),
      primary: createElement("button", { "data-k": "primary" }, "New item"),
    }));
  });
  const header = view.root.findByProps({ "data-testid": "page-header" });
  const order = header.findAll((node) => typeof node.type === "string" && (node.props["data-k"] || node.props["aria-label"] === "Help for this page"))
    .map((node) => node.props["data-k"] ?? "help");
  assert.deepEqual(order, ["switch", "refresh", "primary", "help"]);
  assert.equal(header.findByType("h1").children.join(""), "Work items");
  act(() => view.unmount());
});

test("the purpose opens from the info control beside the title and stays its accessible description", () => {
  const props = { eyebrow: "Agents · Build", title: "Workflows", purpose: "The workflows agents run.", testIds: { purpose: "purpose" } };
  let view;
  act(() => { view = TestRenderer.create(createElement(PageHeader, props)); });
  const info = () => view.root.findByProps({ "aria-label": "About this page" });
  const purpose = () => view.root.findByProps({ "data-testid": "purpose" });
  assert.equal(info().type, "button");
  assert.equal(info().props.type, "button");
  assert.equal(info().props["aria-expanded"], false);
  assert.equal(info().props["aria-controls"], purpose().props.id);
  assert.equal(info().props["aria-describedby"], purpose().props.id);
  assert.equal(purpose().props.hidden, true);
  assert.equal(purpose().children.join(""), props.purpose);

  act(() => info().props.onClick());
  assert.equal(info().props["aria-expanded"], true);
  assert.equal(purpose().props.hidden, false);

  // The shell keeps one header while pages change: the next page starts with its description closed.
  act(() => view.update(createElement(PageHeader, { ...props, title: "Skills", purpose: "Skills agents can use." })));
  assert.equal(info().props["aria-expanded"], false);
  assert.equal(purpose().props.hidden, true);
  act(() => view.unmount());
});

test("a page without a purpose has no info control", () => {
  let view;
  act(() => { view = TestRenderer.create(createElement(PageHeader, { eyebrow: "Work", title: "Repositories" })); });
  assert.equal(view.root.findAllByProps({ "aria-label": "About this page" }).length, 0);
  assert.equal(view.root.findAllByProps({ "aria-label": "Help for this page" }).length, 1);
  act(() => view.unmount());
});

const styles = (file) => readFileSync(new URL(`../../src/styles/chat/${file}`, import.meta.url), "utf8").replace(/\/\*[\s\S]*?\*\//g, "");

test("the header help gives way only at the widths where the rail offers the same help", () => {
  const css = styles("page-header.css");
  const wide = css.indexOf("@media (min-width: 981px)");
  assert.ok(wide > 0);
  assert.match(css.slice(wide), /^@media \(min-width: 981px\) \{\s*\.app-shell \.page-header > \.page-help-button \{\s*display: none;/);
  assert.doesNotMatch(css.slice(0, wide), /page-help-button/);
  // The rail leaves at 980 px, and its help button is there for every page above that.
  assert.match(styles("area-rail.css"), /@media \(max-width: 980px\) \{[\s\S]*?\.area-rail \{\s*display: none;/);
  const rail = readFileSync(new URL("../../src/chat/AreaRail.tsx", import.meta.url), "utf8");
  assert.match(rail, /aria-label=\{text\(locale, "Open page help", "[^"]+"\)\}\s+onClick=\{onOpenHelp\}/);
});

test("on desktop the area label is visually hidden on every page header, not only in some areas", () => {
  assert.match(styles("section-content.css"), /@media \(min-width: 981px\) \{[\s\S]*\n {2}\.page-header \.page-header__eyebrow \{[^}]*clip-path: inset\(50%\)/);
  assert.match(styles("page-header.css"), /\.page-header \{\s*position: relative;/);
});

test("every area header is the shared one,with at most one primary action", () => {
  for (const file of ["chat/work/WorkAreaWorkspace.tsx", "chat/coding/CodingAreaWorkspace.tsx", "chat/agents/AgentsAreaWorkspace.tsx", "admin/components/AdminPanelShell.tsx"]) {
    const source = readFileSync(new URL(`../../src/${file}`, import.meta.url), "utf8");
    assert.match(source, /<PageHeader\b/, file);
    assert.doesNotMatch(source, /className="work-area__header"/, `${file} has no own header`);
    assert.ok((source.match(/primary=\{/g) ?? []).length <= 1, `${file}: one primary action`);
  }
});
