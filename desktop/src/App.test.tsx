import { cleanup, render, screen } from "@testing-library/react";
import { beforeEach, expect, it, vi } from "vitest";
import App from "./App";
import type { Application } from "./types";

const application: Application = {
  id: 1,
  company_name: "Google",
  title: "Data Engineer",
  employment_type: null,
  source: "Google",
  recruiter_name: null,
  compensation: null,
  chances: "low",
  notes: "",
  favorite: false,
  status: "application_submitted",
  anchor_date: "2025-08-25",
  applied_on: "2025-08-25",
  last_event_on: "2025-08-25",
  events: [
    {
      id: 1,
      event_type: "application_submitted",
      occurred_on: "2025-08-25",
      notes: "",
    },
  ],
  created_at: "2026-01-01T00:00:00Z",
  updated_at: "2026-01-01T00:00:00Z",
};

function mockCore(list: Application[], sample: string | null) {
  vi.stubGlobal(
    "fetch",
    vi.fn(async (_input: RequestInfo, init?: RequestInit) => {
      const body = JSON.parse(String(init?.body)) as { method: string };
      const result =
        body.method === "meta"
          ? { schema_version: 1, sample_csv: sample, application_count: list.length }
          : body.method === "summary"
            ? {
                total: list.length,
                by_status: { application_submitted: list.length },
                by_chances: { low: list.length, unset: 0 },
                sources: ["Google"],
              }
            : body.method === "list_applications"
              ? { applications: list, total: list.length }
              : body.method === "get_application"
                ? list[0]
                : null;
      return {
        json: async () => ({ id: 1, ok: result !== null, result, error: { message: "Unknown" } }),
      };
    }),
  );
}

beforeEach(() => {
  cleanup();
  vi.unstubAllGlobals();
  window.history.replaceState(null, "", "/jobs");
});

it("shows an empty library without import actions", async () => {
  mockCore([], "/tmp/application.csv");
  render(<App />);
  expect(await screen.findByText("Nothing to show")).toBeTruthy();
  expect(screen.queryByRole("button", { name: "Import example" })).toBeNull();
  expect(screen.queryByRole("button", { name: "Import CSV" })).toBeNull();
  expect(screen.getByRole("button", { name: "New" })).toBeTruthy();
});

it("stays on the CV when the address is /cv", async () => {
  mockCore([], null);
  window.history.replaceState(null, "", "/cv");
  render(<App />);
  expect(await screen.findByRole("button", { name: "Compile CV" })).toBeTruthy();
  expect(screen.queryByRole("button", { name: "New" })).toBeNull();
  expect(screen.getByRole("link", { name: "CV" }).getAttribute("aria-current")).toBe("page");
});

it("renders an application returned by the core", async () => {
  mockCore([application], null);
  render(<App />);
  expect(await screen.findByRole("button", { name: "Data Engineer, Google, Applied, third week" })).toBeTruthy();
  expect(screen.getAllByText("25 Aug 2025").length).toBeGreaterThan(0);
});
