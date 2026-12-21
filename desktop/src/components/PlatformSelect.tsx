import { useState } from "react";
import { SkillPicker } from "./SkillPicker";

const DEFAULT_PLATFORMS = ["LinkedIn", "Google", "Gmail", "Referral", "Company site"];
const MAX_PLATFORMS = 2;

export function splitPlatforms(value: string): string[] {
  return value
    .split(",")
    .map((item) => item.trim())
    .filter(Boolean);
}

export function joinPlatforms(names: string[]): string {
  return names.join(", ");
}

export function platformOptions(sources: string[], current: string[]): string[] {
  const labels = new Map<string, string>();
  for (const item of [...DEFAULT_PLATFORMS, ...sources.flatMap(splitPlatforms), ...current]) {
    const text = item.trim();
    if (!text) continue;
    const key = text.toLocaleLowerCase();
    if (!labels.has(key)) labels.set(key, text);
  }
  for (const item of current) {
    const text = item.trim();
    if (text) labels.set(text.toLocaleLowerCase(), text);
  }
  return [...labels.values()].sort((left, right) => left.localeCompare(right, undefined, { sensitivity: "base" }));
}

interface PlatformSelectProps {
  value: string;
  sources: string[];
  onChange: (value: string) => void;
}

export function PlatformSelect({ value, sources, onChange }: PlatformSelectProps) {
  const [open, setOpen] = useState(false);
  const [created, setCreated] = useState<string[]>([]);
  const selected = splitPlatforms(value);
  const names = platformOptions([...sources, ...created], selected);

  function choose(next: string[]) {
    onChange(joinPlatforms(next.slice(0, MAX_PLATFORMS)));
  }

  function createPlatform(name: string) {
    const next = name.trim().replace(/\s+/g, " ");
    if (!next) return;
    const existing = names.find((item) => item.toLowerCase() === next.toLowerCase());
    const chosen = existing ?? next;
    if (!existing) setCreated((current) => [...current, chosen]);
    if (selected.includes(chosen) || selected.length >= MAX_PLATFORMS) return;
    choose([...selected, chosen]);
  }

  return (
    <span className="platform-field">
      <span>{selected.length > 0 ? joinPlatforms(selected) : "No platform"}</span>
      <SkillPicker
        names={names}
        selected={selected}
        open={open}
        label="Platform"
        max={MAX_PLATFORMS}
        createLabel="New platform"
        onOpen={() => setOpen((current) => !current)}
        onChange={choose}
        onCreate={createPlatform}
      />
    </span>
  );
}
