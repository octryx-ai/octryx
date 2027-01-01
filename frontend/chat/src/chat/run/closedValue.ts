// Values outside a union become an `unrecognized` marker: an unknown value must never be displayed as success.

export type Unrecognized = { unrecognized: true; raw: string };

export type ClosedValue<T extends string> = T | Unrecognized;
