import { formatClock, formatDateTime } from "../format/dateTime";
import { serverTimeOf } from "../format/serverTime";

export const apiTimeOf = serverTimeOf;

export function formatApiTime(value: string | null | undefined): string {
  const time = apiTimeOf(value);
  return formatDateTime(time);
}

export function formatApiClock(value: string | null | undefined): string {
  const time = apiTimeOf(value);
  return formatClock(time);
}
