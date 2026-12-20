import { expect, it } from "vitest";
import { pathForSection, sectionFromPath } from "./routes";

it("reads jobs and cv from the address", () => {
  expect(sectionFromPath("/jobs")).toBe("applications");
  expect(sectionFromPath("/cv")).toBe("cv");
  expect(sectionFromPath("/cv/")).toBe("cv");
  expect(sectionFromPath("/")).toBe("applications");
  expect(pathForSection("cv")).toBe("/cv");
  expect(pathForSection("applications")).toBe("/jobs");
});
