import type { ComponentType } from "react";

import type { JsonSchema } from "./schemaFormTypes";
import type { FieldModel } from "./schemaWidgets";

export interface SchemaFieldProps {
  pointer: string;
  /** Property name (or item label); humanized unless `label` is given. */
  name: string;
  schema: JsonSchema;
  required: boolean;
  value: unknown;
  onChange: (next: unknown) => void;
  /** Verbatim label, e.g. a map key. */
  label?: string;
}

export interface WidgetProps {
  model: FieldModel;
  id: string;
  value: unknown;
  onChange: (next: unknown) => void;
  describedBy: string | undefined;
  invalid: boolean;
}

export interface NestedField {
  Field: ComponentType<SchemaFieldProps>;
}
