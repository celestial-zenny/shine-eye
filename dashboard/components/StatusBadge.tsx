import { STATUS_LABELS, type Status } from "@/lib/format";

export function StatusBadge({ status }: { status: Status }) {
  return <span className={`badge badge-${status}`}>{STATUS_LABELS[status]}</span>;
}

export function Score({ label, value }: { label: string; value: number | null }) {
  if (value === null) return null;
  return (
    <span className="score">
      {label} <strong>{value}</strong>/100
    </span>
  );
}
