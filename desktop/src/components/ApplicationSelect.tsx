import { useEffect, useId, useRef, useState } from "react";

export interface ApplicationChoice {
  id: number;
  company_name: string | null;
  title: string;
  attached: boolean;
}

export function applicationLabel(item: Pick<ApplicationChoice, "title" | "company_name">): string {
  const company = item.company_name?.trim() || "Unknown company";
  return `${item.title} — ${company}`;
}

export function matchingApplications(applications: ApplicationChoice[], query: string): ApplicationChoice[] {
  const needle = query.trim().toLowerCase();
  const open = applications.filter((item) => !item.attached);
  if (!needle) return open;
  return open.filter((item) => applicationLabel(item).toLowerCase().includes(needle));
}

export function ApplicationSelect({
  applications,
  disabled,
  onAttach,
}: {
  applications: ApplicationChoice[];
  disabled: boolean;
  onAttach: (id: number) => void;
}) {
  const listId = useId();
  const root = useRef<HTMLDivElement>(null);
  const [query, setQuery] = useState("");
  const [open, setOpen] = useState(false);
  const [active, setActive] = useState(0);
  const matches = matchingApplications(applications, query);

  useEffect(() => {
    setActive(0);
  }, [query, open]);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: PointerEvent) {
      if (!root.current?.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("pointerdown", onPointer);
    return () => document.removeEventListener("pointerdown", onPointer);
  }, [open]);

  function choose(id: number) {
    setQuery("");
    setOpen(false);
    onAttach(id);
  }

  return (
    <div className="application-select" ref={root}>
      <label>
        <span className="cv-label">Attach an application</span>
        <input
          role="combobox"
          aria-label="Search applications"
          aria-expanded={open}
          aria-controls={listId}
          aria-autocomplete="list"
          placeholder="Search by role or company"
          value={query}
          disabled={disabled}
          onFocus={() => setOpen(true)}
          onChange={(event) => {
            setQuery(event.target.value);
            setOpen(true);
          }}
          onKeyDown={(event) => {
            if (event.key === "ArrowDown") {
              event.preventDefault();
              setOpen(true);
              setActive((index) => Math.min(index + 1, Math.max(matches.length - 1, 0)));
            }
            if (event.key === "ArrowUp") {
              event.preventDefault();
              setActive((index) => Math.max(index - 1, 0));
            }
            if (event.key === "Enter" && open && matches[active]) {
              event.preventDefault();
              choose(matches[active].id);
            }
            if (event.key === "Escape") setOpen(false);
          }}
        />
      </label>
      {open && !disabled && (
        <ul id={listId} className="application-menu" role="listbox" aria-label="Applications">
          {matches.length === 0 ? (
            <li className="hint">No matching applications.</li>
          ) : (
            matches.map((item, index) => (
              <li key={item.id}>
                <button
                  type="button"
                  role="option"
                  aria-selected={index === active}
                  onMouseEnter={() => setActive(index)}
                  onClick={() => choose(item.id)}
                >
                  {applicationLabel(item)}
                </button>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  );
}
