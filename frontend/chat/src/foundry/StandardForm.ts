import { createElement, useEffect, useId, useRef, useState } from "react";
import type { FormEvent, ReactElement, RefObject } from "react";

import { FieldRow } from "./FormFieldRow";
import { textOf } from "./formContracts";
import type { Focusable, FormErrors, FormField, FormSpec, FormValue, FormValues, StandardFormProps } from "./formContracts";

export type {
  CheckboxField, FormErrors, FormField, FormSpec, FormValue, FormValues, SelectField, SelectOption, StandardFormProps,
  TextField,
} from "./formContracts";

function fieldError(field: FormField, values: FormValues): string | undefined {
  const missing = `${field.label} is required.`;
  if (field.kind === "checkbox") {
    return field.required && values[field.id] !== true ? missing : undefined;
  }
  const value = textOf(values, field.id);
  if (field.required && !value.trim()) return missing;
  if (field.kind === "select") {
    return value && !field.options.some((option) => option.value === value)
      ? "Choose an available option."
      : undefined;
  }
  if (field.maxLength !== undefined && value.length > field.maxLength) {
    return `Use at most ${field.maxLength} characters.`;
  }
  return field.validate?.(value, values);
}

export function validateForm(spec: FormSpec, values: FormValues): Record<string, string> {
  const errors: Record<string, string> = {};
  for (const field of spec.fields) {
    const message = fieldError(field, values);
    if (message) errors[field.id] = message;
  }
  return errors;
}

type SubmissionOptions = Pick<StandardFormProps, "spec" | "values" | "onSubmit"> & {
  fieldErrors: FormErrors;
  error: StandardFormProps["error"];
  pending: boolean;
  disabled: boolean;
};

function useFormSubmission({ spec, values, onSubmit, pending, disabled, fieldErrors, error }: SubmissionOptions) {
  const controls = useRef(new Map<string, Focusable>());
  // State updates arrive too late to stop a second event in the same tick.
  const locked = useRef(false);
  const formRef = useRef<HTMLFormElement>(null);
  // Set by a submit until its failure moved focus; remembers where focus was.
  const awaitingResult = useRef<{ origin: Element | null } | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [attempted, setAttempted] = useState(false);
  const [failed, setFailed] = useState(false);
  // Busy controls stay focusable: disabling the focused one would drop keyboard focus.
  const busy = pending || submitting;

  const submit = async (event: FormEvent<HTMLFormElement>) => {
    event.preventDefault();
    if (locked.current || busy || disabled) return;
    awaitingResult.current = null;
    setFailed(false);
    const errors = validateForm(spec, values);
    const firstInvalid = spec.fields.find((field) => errors[field.id]);
    if (firstInvalid) {
      setAttempted(true);
      controls.current.get(firstInvalid.id)?.focus();
      return;
    }
    locked.current = true;
    awaitingResult.current = { origin: formRef.current?.ownerDocument?.activeElement ?? null };
    setSubmitting(true);
    try {
      await onSubmit(values);
      setAttempted(false);
    } catch {
      setFailed(true);
    } finally {
      locked.current = false;
      setSubmitting(false);
    }
  };
  const clientErrors: FormErrors = attempted ? validateForm(spec, values) : {};
  const errorOf = (field: FormField) => clientErrors[field.id] ?? fieldErrors[field.id];
  const summary = summaryMessages(spec, error, failed, fieldErrors);
  const summaryRef = useFailureFocus({ controls, formRef, awaitingResult, busy }, { spec, errorOf, summary, disabled });

  const canEdit = () => !locked.current && !busy;
  const beginEdit = () => {
    if (!canEdit()) return false;
    awaitingResult.current = null;
    return true;
  };
  const register = (id: string, node: Focusable | null) => {
    if (node) controls.current.set(id, node);
    else controls.current.delete(id);
  };
  return { register, canEdit, beginEdit, formRef, busy, submit, summary, summaryRef, errorOf };
}

type Submission = ReturnType<typeof useFormSubmission>;

function useFailureFocus(
  { controls, formRef, awaitingResult, busy }: {
    controls: { current: Map<string, Focusable> };
    formRef: RefObject<HTMLFormElement>;
    awaitingResult: { current: { origin: Element | null } | null };
    busy: boolean;
  },
  { spec, errorOf, summary, disabled }: {
    spec: FormSpec; errorOf: (field: FormField) => string | undefined; summary: string[]; disabled: boolean;
  },
): RefObject<HTMLDivElement> {
  const summaryRef = useRef<HTMLDivElement>(null);
  // Runs after every render because the host may deliver errors after the request settles.
  useEffect(() => {
    const awaiting = awaitingResult.current;
    if (!awaiting || busy) return;
    const invalid = spec.fields.find(errorOf);
    if (!invalid && !summary.length) return;
    awaitingResult.current = null;
    const page = formRef.current?.ownerDocument;
    const active = page?.activeElement ?? null;
    // Never steal focus from a user who moved elsewhere while waiting.
    if (active && active !== page?.body && active !== awaiting.origin) return;
    (invalid && !disabled ? controls.current.get(invalid.id) : summaryRef.current)?.focus();
  });
  return summaryRef;
}

function summaryMessages(spec: FormSpec, error: string | undefined, failed: boolean, fieldErrors: FormErrors): string[] {
  const fieldIds = new Set(spec.fields.map((field) => field.id));
  return [
    error || (failed ? "The changes could not be submitted. Try again." : undefined),
    ...Object.keys(fieldErrors).filter((id) => !fieldIds.has(id)).map((id) => fieldErrors[id]),
  ].filter((message): message is string => Boolean(message));
}

function formNotices(
  disabledReason: string | undefined, summary: string[], summaryRef: RefObject<HTMLDivElement>,
): (ReactElement | null)[] {
  return [
    disabledReason
      ? createElement("p", { className: "fdy-form-notice", role: "note" }, disabledReason)
      : null,
    summary.length
      ? createElement(
        "div",
        { ref: summaryRef, className: "fdy-form-error", role: "alert", tabIndex: -1 },
        ...summary.map((message, index) => createElement("p", { key: index }, message)),
      )
      : null,
  ];
}

function formActions(
  spec: FormSpec, { canEdit, busy }: Submission, disabled: boolean, onCancel: (() => void) | undefined,
): ReactElement {
  const button = { className: "fdy-form-button", "aria-disabled": busy || undefined };
  return createElement(
    "div",
    { className: "fdy-form-actions" },
    onCancel
      ? createElement(
        "button",
        { ...button, type: "button", onClick: () => { if (canEdit()) onCancel(); } },
        spec.cancelLabel ?? "Cancel",
      )
      : null,
    createElement(
      "button",
      { ...button, type: "submit", className: "fdy-form-button fdy-form-button-primary", disabled },
      busy ? "Working…" : spec.submitLabel,
    ),
  );
}

export function StandardForm({
  spec, values, onChange, onSubmit, onCancel, pending = false, error, fieldErrors = {}, disabledReason,
}: StandardFormProps) {
  const baseId = useId();
  const disabled = Boolean(disabledReason);
  const submission = useFormSubmission({ spec, values, onSubmit, pending, disabled, fieldErrors, error });
  const { register, beginEdit, formRef, busy, submit, summary, summaryRef, errorOf } = submission;
  const titleId = `${baseId}-title`;
  return createElement(
    "form",
    {
      ref: formRef,
      className: "fdy-form",
      noValidate: true,
      autoComplete: "off",
      "aria-labelledby": titleId,
      "aria-busy": busy,
      onSubmit: submit,
    },
    createElement("h2", { id: titleId, className: "fdy-form-title" }, spec.title),
    ...formNotices(disabledReason, summary, summaryRef),
    ...spec.fields.map((field, index) => createElement(FieldRow, {
      key: field.id,
      field,
      controlId: `${baseId}-field-${index}`,
      values,
      error: errorOf(field),
      disabled,
      busy,
      onValue: (value: FormValue) => {
        if (!beginEdit()) return;
        onChange({ ...values, [field.id]: value });
      },
      controlRef: (node: Focusable | null) => register(field.id, node),
    })),
    formActions(spec, submission, disabled, onCancel),
  );
}
