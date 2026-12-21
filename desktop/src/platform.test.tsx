import { cleanup, render, screen } from "@testing-library/react";
import { afterEach, expect, it } from "vitest";
import { PlatformSelect, joinPlatforms, platformOptions, splitPlatforms } from "./components/PlatformSelect";

afterEach(() => {
  cleanup();
});

it("lists the usual platforms and keeps a stored spelling", () => {
  expect(platformOptions(["Google", "Linkedin"], ["Linkedin"])).toEqual([
    "Company site",
    "Gmail",
    "Google",
    "Linkedin",
    "Referral",
  ]);
});

it("keeps two platforms in one field", () => {
  expect(splitPlatforms("LinkedIn, Google")).toEqual(["LinkedIn", "Google"]);
  expect(joinPlatforms(["LinkedIn", "Google"])).toBe("LinkedIn, Google");
});

it("chooses platforms from the same checklist as a description", async () => {
  render(<PlatformSelect value="LinkedIn, Google" sources={["Google"]} onChange={() => undefined} />);
  expect(screen.getByText("LinkedIn, Google")).toBeTruthy();
  screen.getByRole("button", { name: "Platform" }).click();
  expect((await screen.findByRole("button", { name: "LinkedIn" })).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("button", { name: "Google" }).getAttribute("aria-pressed")).toBe("true");
  expect(screen.getByRole("button", { name: "Gmail" })).toHaveProperty("disabled", true);
  expect(screen.getByRole("textbox", { name: "New platform" })).toBeTruthy();
});
