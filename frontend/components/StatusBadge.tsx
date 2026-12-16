// One badge style for each status everywhere in the app (SRS 3.1). The words are
// always shown, so the meaning never depends on colour alone (REQ_NF10).

// Anything not listed here, such as the seal state "No records", shows in grey.
const TONES: Record<string, "amber" | "green" | "red"> = {
  "Pending Seal": "amber",
  Pending: "amber",
  // Record import (UC004): Ready stays grey.
  Importing: "amber",
  Done: "green",
  Sealed: "green",
  Confirmed: "green",
  VERIFIED: "green",
  Failed: "red",
  MISMATCH: "red",
  "Not delivered": "red",
};

export function StatusBadge({ status }: { status: string }) {
  const tone = TONES[status] ?? "gray";
  return <span className={`badge badge-${tone}`}>{status}</span>;
}
