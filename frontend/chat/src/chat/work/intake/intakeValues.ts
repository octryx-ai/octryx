export const listOf = (value: string[] | string | undefined): string[] => (Array.isArray(value) ? value : []);
export const csv = (value: string): string[] => value.split(",").map((entry) => entry.trim()).filter(Boolean);

/** Each value once, in the order it first appears. */
export const distinct = (values: string[]): string[] => values.filter((value, at) => values.indexOf(value) === at);
