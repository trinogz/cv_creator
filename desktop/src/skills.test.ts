import { expect, it } from "vitest";
import { orderSkills } from "./skills";

const google = ["Python", "Apps Script", "GCP", "GCP Pub/Sub", "Vertex", "BigQuery", "LangChain", "RAG", "GenAI"];

it("puts the most specific skill a line mentions first", () => {
  const ordered = orderSkills(
    google,
    "Designed and implemented scripts using Python and Google Apps Script, integrating multiple Google APIs.",
  );
  expect(ordered.slice(0, 2)).toEqual(["Apps Script", "Python"]);
  expect(ordered.slice(2)).toEqual(google.filter((name) => name !== "Apps Script" && name !== "Python"));
});

it("keeps the job order when the line names no skill", () => {
  expect(orderSkills(google, "Led product strategy and execution.")).toEqual(google);
});

it("does not treat a skill as mentioned just because its letters sit across two words", () => {
  const ordered = orderSkills(
    ["Python", ".NET", "RAG"],
    "Developed a RAG pipeline to process thousands of PDF documents.",
  );
  expect(ordered[0]).toBe("RAG");
  expect(ordered.indexOf(".NET")).toBeGreaterThan(0);
});
