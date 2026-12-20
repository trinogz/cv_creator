import type { Application, Compensation, Draft } from "./types";

export const EVENT_TYPES = [
  "application_submitted",
  "application_viewed",
  "recruiter_contacted",
  "screening",
  "interview_scheduled",
  "interview_completed",
  "interview_canceled",
  "technical_assessment",
  "offer_received",
  "rejection_received",
  "application_withdrawn",
] as const;

export const STATUS_ORDER = [...EVENT_TYPES, "no_status"] as const;

export const STATUS_LABELS: Record<string, string> = {
  no_status: "No status",
  application_submitted: "Applied",
  application_viewed: "Application viewed",
  recruiter_contacted: "Contacted",
  screening: "Screening",
  interview_scheduled: "Interview scheduled",
  interview_completed: "Interviewed",
  interview_canceled: "Interview canceled",
  technical_assessment: "Assessment",
  offer_received: "Offer",
  rejection_received: "Rejected",
  application_withdrawn: "Withdrawn",
};

export const EVENT_LABELS: Record<string, string> = {
  application_submitted: "Application submitted",
  application_viewed: "Application viewed",
  recruiter_contacted: "Recruiter contacted",
  screening: "Screening",
  interview_scheduled: "Interview scheduled",
  interview_completed: "Interview completed",
  interview_canceled: "Interview canceled",
  technical_assessment: "Technical assessment",
  offer_received: "Offer received",
  rejection_received: "Rejection received",
  application_withdrawn: "Application withdrawn",
};

export const CHANCE_LABELS: Record<string, string> = {
  low: "Low",
  low_medium: "Low/medium",
  medium: "Medium",
  high: "High",
  unset: "Unset",
};

export function formatDate(iso: string | null): string {
  if (!iso) return "No date";
  const parsed = utcDate(iso);
  if (!parsed) return iso;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

export function monthLabel(iso: string | null): string {
  if (!iso) return "No date";
  const parsed = utcDate(iso);
  if (!parsed) return iso;
  return new Intl.DateTimeFormat("en-GB", {
    month: "long",
    year: "numeric",
    timeZone: "UTC",
  }).format(parsed);
}

export function formatCompensation(compensation: Compensation | null): string {
  if (!compensation) return "";
  const minimum = compensation.minimum;
  const maximum = compensation.maximum;
  let amount = "";
  if (minimum && maximum && minimum !== maximum) {
    amount = `${formatAmount(minimum)}–${formatAmount(maximum)}`;
  } else if (minimum || maximum) {
    amount = formatAmount(minimum || maximum || "");
  }
  const money = [compensation.currency, amount].filter(Boolean).join(" ");
  const withPeriod = compensation.period ? `${money} / ${compensation.period}` : money;
  return withPeriod || compensation.raw || "";
}

export function compensationField(compensation: Compensation | null): string {
  if (!compensation) return "";
  return compensation.raw || formatCompensation(compensation);
}

export function companyLabel(name: string | null): string {
  return name || "Unknown company";
}

export function toDraft(application: Application): Draft {
  return {
    company_name: application.company_name ?? "",
    title: application.title,
    recruiter_name: application.recruiter_name ?? "",
    employment_type: application.employment_type ?? "",
    source: application.source ?? "",
    chances: application.chances ?? "",
    compensation_text: compensationField(application.compensation),
    notes: application.notes,
    favorite: application.favorite,
  };
}

/** How long the latest status has gone without an answer or a later stage. */
export function waitWeek(iso: string | null, today = new Date()): 1 | 2 | 3 {
  const age = iso ? daysSince(iso, today) : 0;
  if (age < 7) return 1;
  if (age < 14) return 2;
  return 3;
}

export function groupByMonth(
  applications: Application[],
): Array<{ label: string; items: Application[] }> {
  const groups: Array<{ label: string; items: Application[] }> = [];
  for (const application of applications) {
    const label = monthLabel(application.last_event_on);
    const current = groups[groups.length - 1];
    if (!current || current.label !== label) {
      groups.push({ label, items: [application] });
    } else {
      current.items.push(application);
    }
  }
  return groups;
}

const SHORT_MONTHS = ["jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec"];

export function lastCompiled(iso: string): string {
  const [year, month, day] = iso.split("-").map(Number);
  const name = SHORT_MONTHS[month - 1];
  if (!year || !name || !day) return "";
  return `last: ${day} ${name}`;
}

function formatAmount(value: string): string {
  const number = Number(value);
  if (!Number.isFinite(number)) return value;
  return new Intl.NumberFormat("en-US", { maximumFractionDigits: 2 }).format(number);
}

function daysSince(iso: string, today: Date): number {
  const event = utcDate(iso);
  if (!event) return 0;
  const current = new Date(Date.UTC(today.getFullYear(), today.getMonth(), today.getDate()));
  return Math.round((current.getTime() - event.getTime()) / 86_400_000);
}

function utcDate(iso: string): Date | null {
  const [year, month, day] = iso.split("-").map(Number);
  if (!year || !month || !day) return null;
  return new Date(Date.UTC(year, month - 1, day));
}
