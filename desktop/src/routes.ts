export type Section = "applications" | "cv";

export function sectionFromPath(path: string): Section {
  const name = path.split("?")[0]?.split("#")[0]?.replace(/\/+$/, "") || "/";
  return name === "/cv" ? "cv" : "applications";
}

export function pathForSection(section: Section): string {
  return section === "cv" ? "/cv" : "/jobs";
}
