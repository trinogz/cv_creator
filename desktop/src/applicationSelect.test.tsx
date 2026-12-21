import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it, vi } from "vitest";
import { ApplicationSelect, matchingApplications, type ApplicationChoice } from "./components/ApplicationSelect";

const applications: ApplicationChoice[] = [
  { id: 1, title: "Data Engineer", company_name: "Google", attached: true },
  { id: 2, title: "Senior Data Scientist", company_name: "OTYMS", attached: false },
  { id: 3, title: "Python Engineer", company_name: "ITJuana", attached: false },
];

afterEach(() => {
  cleanup();
});

it("searches unattached applications by role or company", () => {
  expect(matchingApplications(applications, "otym").map((item) => item.id)).toEqual([2]);
  expect(matchingApplications(applications, "engineer").map((item) => item.id)).toEqual([3]);
  expect(matchingApplications(applications, "").map((item) => item.id)).toEqual([2, 3]);
});

it("attaches the application chosen from the search", async () => {
  const onAttach = vi.fn();
  render(<ApplicationSelect applications={applications} disabled={false} onAttach={onAttach} />);
  expect(screen.queryByRole("option")).toBeNull();
  const search = screen.getByRole("combobox", { name: "Search applications" });
  search.focus();
  expect(await screen.findByRole("option", { name: "Senior Data Scientist — OTYMS" })).toBeTruthy();
  screen.getByRole("option", { name: "Python Engineer — ITJuana" }).click();
  expect(onAttach).toHaveBeenCalledWith(3);
});
