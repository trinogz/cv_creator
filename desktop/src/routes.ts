export type Section = "applications" | "cv" | "letter" | "export" | "people" | "templates";

export function sectionFromPath(path: string): Section {
  const name = path.split("?")[0]?.split("#")[0]?.replace(/\/+$/, "") || "/";
  if (name === "/cv") return "cv";
  if (name === "/letter") return "letter";
  if (name === "/export") return "export";
  if (name === "/people") return "people";
  if (name === "/templates") return "templates";
  return "applications";
}

export function pathForSection(section: Section): string {
  if (section === "cv") return "/cv";
  if (section === "letter") return "/letter";
  if (section === "export") return "/export";
  if (section === "people") return "/people";
  if (section === "templates") return "/templates";
  return "/jobs";
}
