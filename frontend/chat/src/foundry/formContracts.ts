export type FormValue = string | boolean;
export type FormValues = Readonly<Record<string, FormValue>>;
export type FormErrors = Readonly<Record<string, string | undefined>>;

type FieldBase = {
  id: string;
  label: string;
  help?: string;
  required?: boolean;
};
// There is deliberately no password or secret kind: credentials do not belong in this form.
export type TextField = FieldBase & {
  kind: "text";
  multiline?: boolean;
  placeholder?: string;
  maxLength?: number;
  validate?: (value: string, values: FormValues) => string | undefined;
};
export type CheckboxField = FieldBase & { kind: "checkbox" };
export type SelectOption = { value: string; label: string };
export type SelectField = FieldBase & {
  kind: "select";
  options: readonly SelectOption[];
  placeholder?: string;
};
export type FormField = TextField | CheckboxField | SelectField;
export type FormSpec = {
  title: string;
  submitLabel: string;
  cancelLabel?: string;
  fields: readonly FormField[];
};
export type StandardFormProps = {
  spec: FormSpec;
  // The host owns the draft, so it survives validation and server errors.
  values: FormValues;
  onChange: (values: FormValues) => void;
  // Return a promise to keep the form locked until the request settles.
  onSubmit: (values: FormValues) => void | Promise<void>;
  onCancel?: () => void;
  pending?: boolean;
  error?: string;
  // Server errors by field id. The host clears them; they never block a retry.
  fieldErrors?: FormErrors;
  // Set when the capability is missing: explains why the form is read-only.
  disabledReason?: string;
};

export type Focusable = { focus: () => void };

export const textOf = (values: FormValues, id: string): string => {
  const value = values[id];
  return typeof value === "string" ? value : "";
};
