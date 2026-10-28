export function DataNotice({ reason }: { reason: "unconfigured" | "unavailable" }) {
  return (
    <p className="notice" role="status">
      {reason === "unconfigured"
        ? "The data source is not configured yet (set SUPABASE_URL and SUPABASE_ANON_KEY)."
        : "Detection data could not be loaded just now. Please try again in a minute."}
    </p>
  );
}
