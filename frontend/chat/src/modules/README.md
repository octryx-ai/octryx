# First-party UI contributions

The run findings slot is available on the desktop and phone. The host discovers
`src/modules/*/findings.contribution.ts` at build time and loads optional sibling `findings.css`.
To contribute, export a named `contribution` with the following shape from a new module directory.

```ts
import type { Contribution } from "../../foundry/contracts";
import { Findings } from "./Findings";

export const contribution: Contribution<{ value: unknown }> = {
  id: "example.findings", version: 1, slot: "run.findings",
  scope: "both", requires: [], View: Findings,
};
```

The view receives the authorized findings payload and context. Validate the unknown value before displaying it.
The slot does not expose elevated capabilities, decision actions, or a new endpoint. The discovery test rejects
requirements the slot cannot satisfy. Keep module styles scoped. A module targeting an existing slot needs no
changes in the shell. A new slot requires an explicit host contract and mount point.
Do not put credentials or module initialization side effects at file scope. A module that throws during import
can prevent startup. Exercise the production bundle as well as the isolated component.

Import from the chat surface through three public contracts. Use `src/chat/moduleApi.ts` for workspace home,
`src/chat/workflowRun/index.ts` for review findings and `src/chat/knowledge/index.ts` for the lazy Knowledge page.
Add only the named exports a contribution needs. The module boundary check also covers dynamic imports.

## Workspace home

The host discovers named contributions at `src/modules/*/home.contribution.ts`.
Use `Contribution<HomePayload>` with slot `workspace.home` and scope `workspace`.
The shell supplies only active thread summaries from the selected workspace.
A module fetching additional data must scope its request and check the returned workspace.
For work items, require `work.read`. Server checks still apply to every request.
Keep transient state inside the contribution so a workspace change unmounts it.
See the Chat and Work contributions for examples.

## Page finder

The host discovers named contributions at `src/modules/*/navigation.contribution.ts`. Each lists pages that
people can find by searching the navigation. A new entry for an existing page needs no change in the shell.

```ts
import type { NavigationContribution } from "../../features/extensions/pageFinderContract";

export const contribution: NavigationContribution = {
  id: "example.navigation", version: 1, slot: "workspace.navigation",
  pages: [
    { id: "example.runs", area: "work", params: { work_view: "runs" },
      label: { en: "Example runs", de: "Beispielläufe" },
      keywords: { en: ["progress"], de: ["Fortschritt"] } },
  ],
};
```

Entries are data: no functions, addresses, requirements or additional fields. `area` and `params` must name exactly
one page in `src/features/extensions/pageFinderRoutes.ts`. That file, not the module, decides who is offered the page
and whether it needs a workspace. A new kind of page is added there together with its route.
Labels must be unique in each language. Search ignores case and accents and covers both languages.

The running app drops malformed entries, unknown pages and every entry that shares an id with another.
The unit tests reject the same problems in bundled modules. Finding a page grants nothing: the server still
authorizes every request.
