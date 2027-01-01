import type { KeyboardEvent } from "react";

/** A row that opens its detail by click, Enter or Space; a link inside the row keeps its own keys. */
export function openRowProps(key: string, onOpen: () => void) {
  return {
    className: "ob-row-button",
    tabIndex: 0,
    "data-row-key": key,
    onClick: onOpen,
    onKeyDown: (event: KeyboardEvent<HTMLTableRowElement>) => {
      if (event.target !== event.currentTarget || (event.key !== "Enter" && event.key !== " ")) return;
      if (event.key === " ") event.preventDefault();
      onOpen();
    },
  };
}

export const listClass = (current: boolean) => `admin-panel__table ob-cards${current ? "" : " ob-cards--stale"}`;
