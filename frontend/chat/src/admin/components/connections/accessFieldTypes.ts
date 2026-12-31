// One access field of a connection type, as the server describes it.
export type AccessField = {
  key: string; label: string; required: boolean; secret: boolean; kind: string; options: string[]; authKinds: string[];
  placeholder?: string;
};

type Values = Record<string, string>;

export type ProviderAccess = {
  key: string;
  modes: Record<string, string[]>;
  modePrefix?: { mode: string; prefix: string };
  reserved?: (key: string) => boolean;
  visible?: (key: string, values: Values) => boolean;
  deploymentMode?: (values: Values) => { field: string; mode: string; fixed: boolean };
  fieldText?: (key: string, values: Values) => { label: string; placeholder: string } | undefined;
  optionLabel?: (key: string, option: string) => string | null;
  options?: (key: string, values: Values, options: string[]) => string[];
  changed?: (key: string, next: Values) => void;
};
