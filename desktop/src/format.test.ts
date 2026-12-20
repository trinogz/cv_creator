import { expect, it } from "vitest";
import { formatCompensation, formatDate, groupByMonth, lastCompiled, monthLabel, waitWeek } from "./format";
import type { Application } from "./types";

function application(partial: Partial<Application> & Pick<Application, "id" | "title">): Application {
  return {
    company_name: null,
    employment_type: null,
    source: null,
    recruiter_name: null,
    compensation: null,
    chances: null,
    notes: "",
    favorite: false,
    status: "no_status",
    anchor_date: null,
    applied_on: null,
    last_event_on: null,
    events: [],
    created_at: "2026-01-01T00:00:00Z",
    updated_at: "2026-01-01T00:00:00Z",
    ...partial,
  };
}

it("formats spreadsheet dates without shifting the day", () => {
  expect(formatDate("2025-08-18")).toBe("18 Aug 2025");
  expect(monthLabel("2025-08-18")).toBe("August 2025");
  expect(formatDate(null)).toBe("No date");
});

it("formats a parsed salary range", () => {
  expect(
    formatCompensation({
      minimum: "80000",
      maximum: "100000",
      currency: "EUR",
      period: "year",
      raw: "80-100k EUR/year",
    }),
  ).toBe("EUR 80,000–100,000 / year");
});

it("marks the first week green, the second orange, and the third red", () => {
  const today = new Date(2026, 10, 13);
  expect(waitWeek("2026-11-13", today)).toBe(1);
  expect(waitWeek("2026-11-07", today)).toBe(1);
  expect(waitWeek("2026-11-06", today)).toBe(2);
  expect(waitWeek("2026-10-31", today)).toBe(2);
  expect(waitWeek("2026-10-30", today)).toBe(3);
  expect(waitWeek("2026-10-23", today)).toBe(3);
  expect(waitWeek(null, today)).toBe(1);
});

it("groups an already sorted list without reordering it", () => {
  const groups = groupByMonth([
    application({ id: 1, title: "Later", anchor_date: "2026-08-01", last_event_on: "2026-09-04" }),
    application({ id: 2, title: "Same month", anchor_date: "2026-01-01", last_event_on: "2026-09-01" }),
    application({ id: 3, title: "Earlier", anchor_date: "2026-09-04", last_event_on: "2025-08-19" }),
    application({ id: 4, title: "Undated", anchor_date: "2026-09-04", last_event_on: null }),
  ]);
  expect(groups.map((group) => group.label)).toEqual([
    "September 2026",
    "August 2025",
    "No date",
  ]);
  expect(groups[0]?.items.map((item) => item.title)).toEqual(["Later", "Same month"]);
});

it("labels a compilation day as last: 10 dec", () => {
  expect(lastCompiled("2026-12-10")).toBe("last: 10 dec");
});
