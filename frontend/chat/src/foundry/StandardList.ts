import { TableFrame } from "./TableFrame";
import { createElement, useId, useRef, useState } from "react";
import type { ChangeEvent, KeyboardEvent, ReactElement, RefObject } from "react";

import type { Column, ListSpec, StandardListProps } from "./contracts";

function hasUniqueIds(ids: readonly string[]): boolean {
  return ids.every((id) => typeof id === "string" && id.trim() !== "") && new Set(ids).size === ids.length;
}

function findSpecProblem<Row>(spec: ListSpec<Row>, rows: readonly Row[]): string | null {
  if (!hasUniqueIds(spec.columns.map((column) => column.id))) {
    return "This list cannot be shown: column ids must be present and unique.";
  }
  if (!hasUniqueIds(rows.map((row) => spec.keyOf(row)))) {
    return "This list cannot be shown: row keys must be present and unique.";
  }
  return null;
}

function alignClass<Row>(base: string, column: Column<Row>): string {
  return column.align === "right" ? `${base} ${base}--right` : base;
}

// Explicit ARIA roles keep the table semantics when CSS stacks the rows as blocks.
function renderTable<Row>(spec: ListSpec<Row>, rows: readonly Row[], titleId: string): ReactElement {
  const body = createElement(
    "tbody",
    { className: "fdy-list__body", role: "rowgroup" },
    rows.map((row) =>
      createElement(
        "tr",
        { key: spec.keyOf(row), className: "fdy-list__row", role: "row" },
        spec.columns.map((column) =>
          createElement(
            "td",
            { key: column.id, className: alignClass("fdy-list__cell", column), role: "cell" },
            createElement("span", { className: "fdy-list__label", "aria-hidden": true }, column.label),
            createElement("div", { className: "fdy-list__value" }, column.cell(row)),
          ),
        ),
      ),
    ),
  );
  return createElement(
    "div",
    { className: "fdy-list__scroll", role: "region", "aria-labelledby": titleId, tabIndex: 0 },
    createElement(TableFrame, {
      caption: spec.title, tableClass: "fdy-list__table", hiddenClass: "fdy-list__caption", headClass: "fdy-list__head",
      headings: spec.columns.map((column) => ({
        id: column.id, label: column.label, className: alignClass("fdy-list__heading", column),
      })),
    }, body),
  );
}

type ListState = { total: number; shown: number; loading: boolean; filtered: boolean; broken: boolean; failed: boolean };

function statusText({ total, shown, loading, filtered, broken, failed }: ListState, empty: string): string {
  if (loading) return total > 0 ? "Refreshing…" : "Loading…";
  if (broken) return "";
  if (total > 0 && shown === 0) return "No matches.";
  if (filtered && total > 0) return `${shown} of ${total} shown`;
  return total === 0 && !failed ? empty : "";
}

type SearchBoxProps = {
  id: string; label: string; query: string; autoFocus?: boolean;
  inputRef: RefObject<HTMLInputElement>; onQuery: (query: string) => void;
};

function searchBox({ id, label, query, autoFocus, inputRef, onQuery }: SearchBoxProps): ReactElement {
  return createElement(
    "div",
    { className: "fdy-list__search" },
    createElement("label", { className: "fdy-list__search-label", htmlFor: id }, label),
    createElement("input", {
      ref: inputRef,
      id,
      className: "fdy-list__input",
      type: "search",
      autoComplete: "off",
      autoFocus,
      value: query,
      onChange: (event: ChangeEvent<HTMLInputElement>) => onQuery(event.currentTarget.value),
      onKeyDown: (event: KeyboardEvent<HTMLInputElement>) => {
        if (event.key !== "Escape" || query === "") return;
        // Clear the filter first; a second Escape may close a surrounding dialog.
        event.preventDefault();
        event.stopPropagation();
        onQuery("");
      },
    }),
  );
}

function problemAlert(problem: string, loading: boolean, onRetry: (() => void) | undefined): ReactElement {
  // aria-disabled instead of disabled: a retry must not drop keyboard focus.
  const retry = onRetry
    ? createElement(
        "button",
        {
          type: "button",
          className: "fdy-list__button",
          "aria-disabled": loading,
          onClick: () => {
            if (!loading) onRetry();
          },
        },
        "Retry",
      )
    : null;
  return createElement(
    "div",
    { className: "fdy-list__alert", role: "alert" },
    createElement("span", { className: "fdy-list__alert-text" }, problem),
    retry,
  );
}

export function StandardList<Row>(props: StandardListProps<Row>): ReactElement {
  const { spec, rows, loading = false, error, onRetry } = props;
  const [query, setQuery] = useState("");
  const searchRef = useRef<HTMLInputElement>(null);
  const baseId = useId();
  const titleId = `${baseId}-title`;
  const searchId = `${baseId}-search`;

  const { searchText } = spec;
  const needle = searchText ? query.trim().toLowerCase() : "";
  const specProblem = findSpecProblem(spec, rows);
  const problem = specProblem ?? error;
  const visible =
    searchText && needle ? rows.filter((row) => searchText(row).toLowerCase().includes(needle)) : rows;
  const noMatches = !specProblem && rows.length > 0 && visible.length === 0;

  const status = statusText({
    total: rows.length, shown: visible.length, loading, filtered: Boolean(needle), broken: Boolean(specProblem), failed: Boolean(error),
  }, spec.empty);
  const search = searchText
    ? searchBox({
        id: searchId, label: spec.searchLabel ?? `Search ${spec.title}`, query, autoFocus: spec.focusSearchOnMount,
        inputRef: searchRef, onQuery: setQuery,
      })
    : null;

  const clear = noMatches
    ? createElement(
        "button",
        {
          type: "button",
          className: "fdy-list__button",
          onClick: () => {
            setQuery("");
            searchRef.current?.focus();
          },
        },
        "Clear search",
      )
    : null;

  return createElement(
    "div",
    { className: "fdy-list", role: "group", "aria-labelledby": titleId, "aria-busy": loading },
    createElement(
      "div",
      { className: "fdy-list__header" },
      createElement("div", { id: titleId, className: "fdy-list__title" }, spec.title),
      search,
    ),
    problem ? problemAlert(problem, loading, onRetry) : null,
    // Always mounted so assistive technology announces every change.
    createElement("div", { className: "fdy-list__status", role: "status" }, status),
    clear,
    !specProblem && visible.length > 0 ? renderTable(spec, visible, titleId) : null,
  );
}
