import { useEffect, useRef, useState } from "react";

export function SkillPicker({
  names,
  selected,
  open,
  label,
  onOpen,
  onChange,
  onCreate,
  max,
  createLabel = "New skill",
}: {
  names: string[];
  selected: string[];
  open: boolean;
  label: string;
  onOpen: () => void;
  onChange: (next: string[]) => void;
  onCreate?: (name: string) => void;
  max?: number;
  createLabel?: string;
}) {
  const root = useRef<HTMLSpanElement>(null);
  const [fresh, setFresh] = useState("");

  function commitFresh() {
    const next = fresh.trim();
    setFresh("");
    if (next) onCreate?.(next);
  }

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) onOpen();
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") onOpen();
    }
    document.addEventListener("pointerdown", onPointer);
    document.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("pointerdown", onPointer);
      document.removeEventListener("keydown", onKey);
    };
  }, [open, onOpen]);

  return (
    <span className="skill-picker" ref={root}>
      <button
        type="button"
        className={selected.length > 0 ? "skill-picker-button on" : "skill-picker-button"}
        aria-label={label}
        aria-expanded={open}
        onClick={onOpen}
      >
        <SkillIcon />
      </button>
      {open && (
        <div className="skill-menu" role="group" aria-label={label}>
          <div className="skill-menu-items">
            {names.map((name) => {
              const checked = selected.includes(name);
              const full = max != null && selected.length >= max && !checked;
              return (
                <button
                  key={name}
                  type="button"
                  className={checked ? "on" : undefined}
                  aria-pressed={checked}
                  disabled={full}
                  onClick={() => onChange(checked ? selected.filter((item) => item !== name) : [...selected, name])}
                >
                  <span className="check" aria-hidden="true">{checked ? "✓" : ""}</span>
                  {name}
                </button>
              );
            })}
          </div>
          {onCreate && (
            <input
              className="skill-create"
              aria-label={createLabel}
              placeholder={createLabel}
              value={fresh}
              onChange={(event) => setFresh(event.target.value)}
              onKeyDown={(event) => {
                if (event.key === "Enter") {
                  event.preventDefault();
                  commitFresh();
                }
              }}
            />
          )}
        </div>
      )}
    </span>
  );
}

function SkillIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path
        fill="currentColor"
        d="M4 6.5h9v2H4v-2zm0 4.5h9v2H4v-2zm0 4.5h6v2H4v-2zm11.2-7.2 1.4-1.4 3.8 3.8-1.4 1.4-3.8-3.8zm-1.1 4.1 1.4 1.4 4.5-4.5 1.4 1.4-5.9 5.9-2.8-2.8 1.4-1.4z"
      />
    </svg>
  );
}
