import { useEffect, useRef, useState } from "react";
import { personName, type PeopleState, type Person } from "../types";
import { Modal } from "./Modal";

interface PersonMenuProps {
  people: PeopleState | null;
  onSelect: (id: number) => void;
  onCreate: (given: string, family: string) => Promise<void>;
  onSave: (person: Person) => Promise<void>;
}

export function PersonMenu({ people, onSelect, onCreate, onSave }: PersonMenuProps) {
  const active = people?.users.find((item) => item.id === people.active_id) ?? null;
  const [open, setOpen] = useState(false);
  const [adding, setAdding] = useState(false);
  const [editing, setEditing] = useState(false);
  const [given, setGiven] = useState("");
  const [family, setFamily] = useState("");
  const [draft, setDraft] = useState<Person | null>(null);
  const [error, setError] = useState<string | null>(null);
  const root = useRef<HTMLDivElement>(null);

  useEffect(() => {
    if (!open) return;
    function onPointer(event: MouseEvent) {
      if (root.current && !root.current.contains(event.target as Node)) setOpen(false);
    }
    function onKey(event: KeyboardEvent) {
      if (event.key === "Escape") setOpen(false);
    }
    window.addEventListener("mousedown", onPointer);
    window.addEventListener("keydown", onKey);
    return () => {
      window.removeEventListener("mousedown", onPointer);
      window.removeEventListener("keydown", onKey);
    };
  }, [open]);

  return (
    <div className="brand person-menu" ref={root}>
      <button
        type="button"
        className="person-name"
        aria-haspopup="menu"
        aria-expanded={open}
        onClick={() => setOpen((value) => !value)}
      >
        {personName(active)}
      </button>
      <span>{people && people.users.length > 1 ? `${people.users.length} people` : "Local"}</span>
      {open && (
        <div className="person-pop" role="menu">
          {(people?.users ?? [])
            .filter((person) => person.id !== active?.id)
            .map((person) => (
              <button
                key={person.id}
                type="button"
                role="menuitem"
                onClick={() => {
                  setOpen(false);
                  onSelect(person.id);
                }}
              >
                {personName(person)}
              </button>
            ))}
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              setDraft(active);
              setEditing(true);
            }}
          >
            Edit this person
          </button>
          <button
            type="button"
            role="menuitem"
            onClick={() => {
              setOpen(false);
              setGiven("");
              setFamily("");
              setError(null);
              setAdding(true);
            }}
          >
            Add person
          </button>
        </div>
      )}
      {adding && (
        <Modal title="Add person" onClose={() => setAdding(false)}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setError(null);
              void onCreate(given, family)
                .then(() => setAdding(false))
                .catch((caught: unknown) => {
                  setError(caught instanceof Error ? caught.message : "Could not add that person.");
                });
            }}
          >
            {error && <p role="alert">{error}</p>}
            <label>
              Given name
              <input value={given} onChange={(event) => setGiven(event.target.value)} />
            </label>
            <label>
              Family name
              <input value={family} onChange={(event) => setFamily(event.target.value)} />
            </label>
            <button type="submit" className="primary">
              Add
            </button>
          </form>
        </Modal>
      )}
      {editing && draft && (
        <Modal title="Edit person" onClose={() => setEditing(false)}>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              setError(null);
              void onSave(draft)
                .then(() => setEditing(false))
                .catch((caught: unknown) => {
                  setError(caught instanceof Error ? caught.message : "Could not save that person.");
                });
            }}
          >
            {error && <p role="alert">{error}</p>}
            {(
              [
                ["given_name", "Given name"],
                ["family_name", "Family name"],
                ["email", "Email"],
                ["phone", "Phone"],
                ["linkedin", "LinkedIn"],
                ["github", "GitHub"],
                ["address", "Address"],
              ] as const
            ).map(([key, label]) => (
              <label key={key}>
                {label}
                <input
                  value={draft[key] ?? ""}
                  onChange={(event) => setDraft({ ...draft, [key]: event.target.value })}
                />
              </label>
            ))}
            <button type="submit" className="primary">
              Save
            </button>
          </form>
        </Modal>
      )}
    </div>
  );
}
