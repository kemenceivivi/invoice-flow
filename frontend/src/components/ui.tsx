import type { ReactNode } from "react";
import type { Direction, DocumentStatus } from "../api";
import { STATUS_LABELS } from "../format";
import { Icon } from "./Icon";

const STATUS: Record<DocumentStatus, { tone: string; icon: string }> = {
  queued: { tone: "neutral", icon: "clock" },
  processing: { tone: "info", icon: "loader-circle" },
  review: { tone: "warning", icon: "triangle-alert" },
  waiting_fx: { tone: "warning", icon: "landmark" },
  completed: { tone: "success", icon: "circle-check" },
  duplicate: { tone: "neutral", icon: "copy" },
  error: { tone: "danger", icon: "circle-x" },
};

export function StatusBadge({ status, title }: { status: DocumentStatus; title?: string }) {
  const { tone, icon } = STATUS[status];
  return (
    <span className={`badge badge--${tone}`} title={title || undefined}>
      <Icon name={icon} className={status === "processing" ? "spin" : ""} />
      {STATUS_LABELS[status]}
    </span>
  );
}

export function DirectionPill({ direction }: { direction: Direction | null | undefined }) {
  if (!direction) return <span className="muted">–</span>;
  return direction === "incoming" ? (
    <span className="pill pill--in">
      <Icon name="arrow-down-left" />
      bejövő
    </span>
  ) : (
    <span className="pill pill--out">
      <Icon name="arrow-up-right" />
      kimenő
    </span>
  );
}

export function EmptyState({
  icon,
  title,
  text,
  children,
}: {
  icon: string;
  title: string;
  text?: string;
  children?: ReactNode;
}) {
  return (
    <div className="empty">
      <div className="empty__icon">
        <Icon name={icon} />
      </div>
      <p className="empty__title">{title}</p>
      {text && <p className="empty__text">{text}</p>}
      {children}
    </div>
  );
}

export function Skeleton() {
  return (
    <div className="card__body">
      <div className="skeleton skeleton--block" />
    </div>
  );
}

/** Definition list of label / value pairs. */
export function KeyValues({ pairs, compact = false }: { pairs: [string, ReactNode][]; compact?: boolean }) {
  return (
    <dl className={compact ? "kv kv--compact" : "kv"}>
      {pairs.map(([label, value]) => (
        <KvPair key={label} label={label} value={value} />
      ))}
    </dl>
  );
}

function KvPair({ label, value }: { label: string; value: ReactNode }) {
  return (
    <>
      <dt>{label}</dt>
      <dd>{value}</dd>
    </>
  );
}
