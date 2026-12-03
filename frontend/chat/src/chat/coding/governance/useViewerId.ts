import { useEffect, useState } from "react";

// The signed-in person's id, for the four-eyes hints (the server decides).
export function useViewerId(): string {
  const [viewerId, setViewerId] = useState("");
  useEffect(() => {
    let current = true;
    void fetch("/api/v1/auth/me", { credentials: "same-origin" }).then((r) => (r.ok ? r.json() : null))
      .then((me: { id?: string } | null) => { if (current && me?.id) setViewerId(me.id); }).catch(() => {});
    return () => { current = false; };
  }, []);
  return viewerId;
}
