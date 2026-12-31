import { createElement } from "react";
import type { ReactElement } from "react";

import { textOf } from "./formContracts";
import type { Focusable, FormField, FormValue, FormValues, SelectField } from "./formContracts";

type FieldRowProps = {
  field: FormField;
  controlId: string;
  values: FormValues;
  error?: string;
  disabled: boolean;
  busy: boolean;
  onValue: (value: FormValue) => void;
  controlRef: (node: Focusable | null) => void;
};

function selectOptions(field: SelectField, value: string): ReactElement[] {
  const known = (candidate: string) => field.options.some((option) => option.value === candidate);
  const items = field.options.map((option) =>
    createElement("option", { key: `option-${option.value}`, value: option.value }, option.label));
  if (!known("")) {
    items.unshift(createElement("option", { key: "empty", value: "" }, field.placeholder ?? "Select an option"));
  }
  // Without this the browser would display a different option than the stored value.
  if (value && !known(value)) {
    items.push(createElement("option", { key: "stale", value, disabled: true }, `${value} (unavailable)`));
  }
  return items;
}

type ControlProps = Pick<FieldRowProps, "field" | "values" | "busy" | "onValue"> & { shared: Record<string, unknown> };

function fieldControl({ field, values, busy, onValue, shared }: ControlProps): ReactElement {
  if (field.kind === "checkbox") {
    return createElement("input", {
      ...shared,
      type: "checkbox",
      className: "fdy-form-checkbox",
      checked: values[field.id] === true,
      onChange: (event: { target: { checked: boolean } }) => onValue(event.target.checked),
    });
  }
  const value = textOf(values, field.id);
  const input = {
    ...shared,
    className: "fdy-form-control",
    value,
    onChange: (event: { target: { value: string } }) => onValue(event.target.value),
  };
  if (field.kind === "select") return createElement("select", input, ...selectOptions(field, value));
  const textProps = { ...input, readOnly: busy, placeholder: field.placeholder, autoComplete: "off" };
  return field.multiline
    ? createElement("textarea", { ...textProps, rows: 4 })
    : createElement("input", { ...textProps, type: "text" });
}

export function FieldRow({ field, controlId, values, error, disabled, busy, onValue, controlRef }: FieldRowProps) {
  const helpId = field.help ? `${controlId}-help` : undefined;
  const errorId = error ? `${controlId}-error` : undefined;
  const shared = {
    id: controlId,
    name: field.id,
    disabled,
    ref: controlRef,
    "aria-disabled": busy || undefined,
    "aria-required": Boolean(field.required),
    "aria-invalid": Boolean(error),
    "aria-describedby": [helpId, errorId].filter(Boolean).join(" ") || undefined,
  };
  const control = fieldControl({ field, values, busy, onValue, shared });
  const label = createElement(
    "label",
    { key: "label", className: "fdy-form-label", htmlFor: controlId },
    field.label,
    field.required
      ? createElement("span", { className: "fdy-form-required", "aria-hidden": true }, " *")
      : null,
  );
  const head = field.kind === "checkbox"
    ? createElement("div", { className: "fdy-form-check" }, control, label)
    : createElement("div", { className: "fdy-form-stack" }, label, control);
  return createElement(
    "div",
    { className: "fdy-form-field" },
    head,
    helpId ? createElement("p", { id: helpId, className: "fdy-form-help" }, field.help) : null,
    errorId ? createElement("p", { id: errorId, className: "fdy-form-field-error" }, error) : null,
  );
}
