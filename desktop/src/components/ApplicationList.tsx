import { useEffect, type KeyboardEvent } from "react";
import {
  CHANCE_LABELS,
  STATUS_LABELS,
  companyLabel,
  formatDate,
  groupByMonth,
  waitWeek,
} from "../format";
import type { Application } from "../types";

interface ApplicationListProps {
  applications: Application[];
  selectedId: number | null;
  onSelect: (id: number) => void;
  onFavorite: (application: Application) => void;
}

export function ApplicationList({
  applications,
  selectedId,
  onSelect,
  onFavorite,
}: ApplicationListProps) {
  const groups = groupByMonth(applications);

  useEffect(() => {
    if (selectedId == null) return;
    document.getElementById(`application-${selectedId}`)?.scrollIntoView?.({ block: "nearest" });
  }, [selectedId]);

  function onKeyDown(event: KeyboardEvent<HTMLDivElement>) {
    if (event.key !== "ArrowDown" && event.key !== "ArrowUp") return;
    event.preventDefault();
    const index = applications.findIndex((item) => item.id === selectedId);
    const step = event.key === "ArrowDown" ? 1 : -1;
    const next = applications[Math.min(applications.length - 1, Math.max(0, index + step))];
    if (next) onSelect(next.id);
  }

  return (
    <div className="list" onKeyDown={onKeyDown} tabIndex={0}>
      {groups.map((group) => (
        <section key={group.label} aria-label={group.label}>
          <h2 className="month">{group.label}</h2>
          {group.items.map((item) => {
            const week = waitWeek(item.last_event_on);
            const label = `${item.title}, ${companyLabel(item.company_name)}, ${
              STATUS_LABELS[item.status] ?? item.status
            }, ${WAIT_LABEL[week]}`;
            return (
              <div key={item.id} className="row-wrap">
                <button
                  id={`application-${item.id}`}
                  type="button"
                  className={item.id === selectedId ? "row selected" : "row"}
                  data-wait={week}
                  aria-current={item.id === selectedId ? "true" : undefined}
                  aria-label={label}
                  onClick={() => onSelect(item.id)}
                >
                  <span className="row-title">{item.title}</span>
                  <time dateTime={item.last_event_on ?? undefined}>{formatDate(item.last_event_on)}</time>
                  <span className="row-company">{companyLabel(item.company_name)}</span>
                  <span className="row-meta">
                    <span className="status" data-status={item.status}>
                      {STATUS_LABELS[item.status] ?? item.status}
                    </span>
                    {item.chances && <span>{CHANCE_LABELS[item.chances] ?? item.chances}</span>}
                    {item.source && <span>{item.source}</span>}
                  </span>
                </button>
                <button
                  type="button"
                  className={item.favorite ? "star on" : "star"}
                  aria-pressed={item.favorite}
                  aria-label={item.favorite ? `Remove favorite from ${item.title}` : `Favorite ${item.title}`}
                  onClick={() => onFavorite(item)}
                >
                  <StarIcon filled={item.favorite} />
                </button>
              </div>
            );
          })}
        </section>
      ))}
    </div>
  );
}

const WAIT_LABEL = {
  1: "first week",
  2: "second week",
  3: "third week",
} as const;

function StarIcon({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path
        d="M12 3.2l2.4 5.1 5.6.7-4.1 3.8 1.1 5.5L12 15.8 7 18.3l1.1-5.5L4 9l5.6-.7L12 3.2z"
        fill={filled ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}
