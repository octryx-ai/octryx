// Live delivery can race the replay batch. A high-water mark alone would drop earlier offers in that batch.
export function offerCursor() {
  let confirmed = 0;
  let anchor: string | undefined;
  const seen = new Map<string, number>();
  return {
    afterEventId: () => anchor,
    after: () => confirmed === 0 ? "0" : String(confirmed).padStart(12, "0"),
    // Only the current socket confirms a complete batch. A restored log can restart below the old cursor.
    synced(cursor: unknown) {
      if (typeof cursor !== "string" || !/^\d{1,12}$/.test(cursor)) return;
      const next = Number(cursor);
      if (confirmed !== next || !next) anchor = undefined;
      confirmed = next;
      for (const [id, index] of seen) {
        if (index === confirmed && confirmed !== 0) anchor = id;
      }
    },
    accept({ cursor, eventId }: Record<string, unknown>) {
      if (cursor === undefined) return true;
      if (typeof cursor !== "string" || !/^\d{1,12}$/.test(cursor) || typeof eventId !== "string") return false;
      if (seen.has(eventId)) return false;
      seen.set(eventId, Number(cursor));
      if (seen.size > 400) seen.delete(seen.keys().next().value!);
      return true;
    },
  };
}
