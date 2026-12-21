import { expect, it } from "vitest";
import { pathForSection, sectionFromPath } from "./routes";

it("reads jobs and cv from the address", () => {
  expect(sectionFromPath("/jobs")).toBe("applications");
  expect(sectionFromPath("/cv")).toBe("cv");
  expect(sectionFromPath("/cv/")).toBe("cv");
  expect(sectionFromPath("/letter")).toBe("letter");
  expect(sectionFromPath("/export")).toBe("export");
  expect(sectionFromPath("/people")).toBe("people");
  expect(sectionFromPath("/templates")).toBe("templates");
  expect(sectionFromPath("/")).toBe("applications");
  expect(pathForSection("cv")).toBe("/cv");
  expect(pathForSection("letter")).toBe("/letter");
  expect(pathForSection("export")).toBe("/export");
  expect(pathForSection("people")).toBe("/people");
  expect(pathForSection("templates")).toBe("/templates");
  expect(pathForSection("applications")).toBe("/jobs");
});
