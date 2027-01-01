export type Phone = {
  id: string;
  name: string;
  createdAt: string;
  lastSeenAt: string | null;
  expiresAt: string;
  current: boolean;
};

export function readPhones(raw: unknown): Phone[] {
  const items =
    raw && typeof raw === "object" ? (raw as { items?: unknown }).items : null;
  if (!Array.isArray(items)) return [];
  return items.flatMap((item) => {
    const row =
      item && typeof item === "object" ? (item as Record<string, unknown>) : {};
    if (typeof row.id !== "string" || typeof row.name !== "string") return [];
    return [
      {
        id: row.id,
        name: row.name,
        createdAt: String(row.created_at ?? ""),
        lastSeenAt:
          typeof row.last_seen_at === "string" ? row.last_seen_at : null,
        expiresAt: String(row.login_expires_at ?? ""),
        current: row.this_device === true,
      },
    ];
  });
}
