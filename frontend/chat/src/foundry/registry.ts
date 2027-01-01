// Explicit registry for trusted, statically imported view contributions.
// createSlot throws on registration errors; createHostSlot quarantines invalid entries.
// A malformed view context resolves to no views.
import { Fragment, createElement } from "react";
import type { ReactElement } from "react";
import { ContributionBoundary } from "./ContributionBoundary";
import type { Contribution, Scope, Slot, ViewContext } from "./contracts";

export type SlotRegistry<P> = {
  resolve(context: ViewContext): readonly Contribution<P>[];
  // Labels of quarantined entries; empty where the host slot itself is not allowed.
  rejected(context: ViewContext): readonly string[];
};

export type HostSlot = {
  name: string;
  requires: readonly string[];
  scope: Scope | "both";
  contributions: readonly unknown[];
};

const STABLE_ID = /^[A-Za-z][A-Za-z0-9]*(?:[._:/-][A-Za-z0-9]+)*$/;
const COMPONENT_TYPES: readonly unknown[] = [
  Symbol.for("react.memo"),
  Symbol.for("react.forward_ref"),
  Symbol.for("react.lazy"),
];

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}

function isStableId(value: unknown): value is string {
  return typeof value === "string" && STABLE_ID.test(value);
}

function isToken(value: unknown): value is string {
  return typeof value === "string" && value !== "" && value.trim() === value;
}

function isTokenList(value: unknown): value is readonly string[] {
  // Array.from exposes holes in sparse arrays, which every() would skip.
  return Array.isArray(value) && Array.from(value).every(isToken);
}

function isScope(value: unknown): value is Scope | "both" {
  return value === "workspace" || value === "global" || value === "both";
}

function isComponent(value: unknown): boolean {
  return typeof value === "function" || (isRecord(value) && COMPONENT_TYPES.includes(value.$$typeof));
}

function checkAccess(source: Record<string, unknown>, prefix: string, errors: Set<string>): void {
  if (!isScope(source.scope)) {
    errors.add(`${prefix}scope must be "workspace", "global" or "both"`);
  }
  if (!isTokenList(source.requires)) {
    errors.add(`${prefix}requires must be an array of non-empty, trimmed strings`);
  } else if (new Set(source.requires).size !== source.requires.length) {
    errors.add(`${prefix}requires contains duplicates`);
  }
}

function checkContribution(
  entry: unknown,
  index: number,
  spec: Record<string, unknown>,
  seen: Set<string>,
  errors: Set<string>,
): void {
  const label = `contributions[${index}]`;
  if (!isRecord(entry)) {
    errors.add(`${label} must be an object`);
    return;
  }
  if (!isStableId(entry.id)) {
    errors.add(`${label}.id must be a stable identifier`);
  } else if (seen.has(entry.id)) {
    errors.add(`duplicate contribution id "${entry.id}"`);
  } else {
    seen.add(entry.id);
  }
  if (entry.version !== 1) errors.add(`${label}.version must be 1`);
  if (entry.slot !== spec.name) errors.add(`${label}.slot must be "${String(spec.name)}"`);
  checkAccess(entry, `${label}.`, errors);
  if (
    isScope(entry.scope) && isScope(spec.scope) &&
    entry.scope !== "both" && spec.scope !== "both" && entry.scope !== spec.scope
  ) {
    errors.add(`${label}.scope "${entry.scope}" is incompatible with slot scope "${spec.scope}"`);
  }
  if (!isComponent(entry.View)) errors.add(`${label}.View must be a React component`);
}

function assertValidSpec(spec: unknown): void {
  if (!isRecord(spec)) throw new TypeError("Invalid slot: spec must be an object");
  const errors = new Set<string>();
  if (!isStableId(spec.name)) errors.add("name must be a stable identifier");
  checkAccess(spec, "", errors);
  if (!Array.isArray(spec.contributions)) {
    errors.add("contributions must be an array");
  } else {
    const seen = new Set<string>();
    Array.from(spec.contributions).forEach((entry: unknown, index) => {
      checkContribution(entry, index, spec, seen, errors);
    });
  }
  if (errors.size > 0) {
    throw new TypeError(`Invalid slot "${String(spec.name)}":\n- ${Array.from(errors).join("\n- ")}`);
  }
}

function isViewContext(value: unknown): value is ViewContext {
  return isRecord(value)
    && (value.workspaceId === null || isToken(value.workspaceId))
    && (value.surface === "desktop" || value.surface === "phone")
    && isTokenList(value.capabilities);
}

function allows(context: unknown, allowed: Scope | "both", requires: readonly string[]): boolean {
  if (!isViewContext(context)) return false;
  const scope: Scope = context.workspaceId === null ? "global" : "workspace";
  const granted = new Set(context.capabilities);
  return (allowed === "both" || allowed === scope) && requires.every((name) => granted.has(name));
}

export function createSlot<P>(spec: Slot<P>): SlotRegistry<P> {
  assertValidSpec(spec);
  return buildRegistry(spec, []);
}

// For running hosts: one bad module must not stop the app. The host definition itself stays strict.
export function createHostSlot<P>(spec: HostSlot): SlotRegistry<P> {
  const { contributions } = spec;
  assertValidSpec({ ...spec, contributions: Array.isArray(contributions) ? [] : contributions });
  const entries: unknown[] = Array.from(contributions);
  const idOf = (entry: unknown): string | null => (isRecord(entry) && isStableId(entry.id) ? entry.id : null);
  const counts = new Map<string, number>();
  for (const entry of entries) {
    const id = idOf(entry);
    if (id !== null) counts.set(id, (counts.get(id) ?? 0) + 1);
  }
  const accepted: Contribution<P>[] = [];
  const rejected = new Set<string>();
  entries.forEach((entry, index) => {
    const id = idOf(entry);
    const errors = new Set<string>();
    checkContribution(entry, index, spec, new Set(), errors);
    // No collider wins: load order must not decide which view is shown.
    if (id === null || errors.size > 0 || counts.get(id) !== 1) rejected.add(id ?? `entry ${index + 1}`);
    else accepted.push(entry as Contribution<P>);
  });
  return buildRegistry({ ...spec, contributions: accepted }, Array.from(rejected));
}

function buildRegistry<P>(spec: Slot<P>, rejectedLabels: readonly string[]): SlotRegistry<P> {
  const rejected = Object.freeze([...rejectedLabels]);
  const hostScope = spec.scope;
  const hostRequires = Object.freeze([...spec.requires]);
  const contributions = spec.contributions.map((entry): Contribution<P> => Object.freeze({
    id: entry.id,
    version: entry.version,
    slot: entry.slot,
    scope: entry.scope,
    requires: Object.freeze([...entry.requires]),
    View: entry.View,
  }));

  return Object.freeze({
    resolve(context: ViewContext): readonly Contribution<P>[] {
      if (!allows(context, hostScope, hostRequires)) return Object.freeze([]);
      return Object.freeze(contributions.filter((entry) => allows(context, entry.scope, entry.requires)));
    },
    rejected(context: ViewContext): readonly string[] {
      return allows(context, hostScope, hostRequires) ? rejected : Object.freeze([]);
    },
  });
}

export type SlotOutletProps<P> = {
  registry: SlotRegistry<P>;
  context: ViewContext;
  value: P;
};

export function SlotOutlet<P>({ registry, context, value }: SlotOutletProps<P>): ReactElement | null {
  const views = registry.resolve(context);
  const rejected = registry.rejected(context);
  if (views.length === 0 && rejected.length === 0) return null;
  return createElement(
    Fragment,
    null,
    rejected.length > 0
      ? createElement("div", { role: "status" }, `Unavailable extension views: ${rejected.join(", ")}`)
      : null,
    views.map(({ id, slot, View }) => createElement(
      ContributionBoundary,
      // JSON keeps a null workspace distinct from one named "null".
      { key: JSON.stringify([slot, context.workspaceId, context.surface, id]), id },
      // Host-owned props come last so value cannot replace them.
      createElement<P & { context: ViewContext }>(View, { ...value, context }),
    )),
  );
}
