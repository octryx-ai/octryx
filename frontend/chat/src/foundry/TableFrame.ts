import { createElement as h, type ReactNode } from "react";

export type TableHeading = {
  id: string;
  label: string;
  align?: "left" | "right";
  width?: string;
  hidden?: boolean;
  className?: string;
};

type TableProps = {
  caption: string;
  headings: readonly TableHeading[];
  tableClass: string;
  hiddenClass: string;
  headClass?: string;
  children?: ReactNode;
};

// Explicit roles preserve semantics even when a narrow container stacks the cells.
export function TableFrame({ caption, headings, tableClass, hiddenClass, headClass, children }: TableProps) {
  return h("table", { className: tableClass, role: "table" },
    h("caption", { className: hiddenClass }, caption),
    h("thead", { className: headClass, role: "rowgroup" },
      h("tr", { role: "row" }, headings.map(({ id, label, align, width, hidden, className }) =>
        h("th", { key: id, className, role: "columnheader", scope: "col", style: { textAlign: align, width } },
          hidden ? h("span", { className: hiddenClass }, label) : label)))),
    children);
}
