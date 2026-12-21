import { useState } from "react";
import { rpc } from "../api";
import { personName, type PeopleState, type Person } from "../types";
import { Modal } from "./Modal";

interface PeopleSectionProps {
  people: PeopleState;
  onChange: (next: PeopleState) => void;
}

const FIELDS: Array<{ key: keyof Person; label: string }> = [
  { key: "given_name", label: "Given name" },
  { key: "family_name", label: "Family name" },
  { key: "email", label: "Email" },
  { key: "phone", label: "Phone" },
  { key: "linkedin", label: "LinkedIn" },
  { key: "github", label: "GitHub" },
  { key: "address", label: "Address" },
];

export function PeopleSection({ people, onChange }: PeopleSectionProps) {
  const active = people.users.find((item) => item.id === people.active_id) ?? people.users[0] ?? null;
  const [editing, setEditing] = useState(false);
  const [draft, setDraft] = useState<Person | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  async function choose(id: number) {
    setError(null);
    setEditing(false);
    try {
      onChange(await rpc<PeopleState>("select_user", { id }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not switch person.");
    }
  }

  async function save() {
    if (!draft) return;
    setError(null);
    try {
      onChange(
        await rpc<PeopleState>("save_user", {
          id: draft.id,
          given_name: draft.given_name,
          family_name: draft.family_name,
          email: draft.email ?? "",
          phone: draft.phone ?? "",
          linkedin: draft.linkedin ?? "",
          github: draft.github ?? "",
          address: draft.address ?? "",
        }),
      );
      setEditing(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save that person.");
    }
  }

  async function remove() {
    if (!active) return;
    setError(null);
    try {
      onChange(await rpc<PeopleState>("delete_user", { id: active.id }));
      setConfirming(false);
      setEditing(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove that person.");
    }
  }

  return (
    <section className="people" aria-label="People">
      <aside className="people-list">
        {people.users.map((person) => (
          <button
            key={person.id}
            type="button"
            className={person.id === active?.id ? "person-row on" : "person-row"}
            onClick={() => void choose(person.id)}
          >
            {personName(person)}
          </button>
        ))}
      </aside>
      <div className="people-detail">
        {error && <p role="alert">{error}</p>}
        {active && (
          <>
            <header className="detail-title">
              <h2>{personName(active)}</h2>
              <button
                type="button"
                className="icon-button"
                aria-label={editing ? "Close editor" : "Edit person"}
                onClick={() => {
                  setDraft(active);
                  setEditing((value) => !value);
                }}
              >
                {editing ? "×" : "✎"}
              </button>
            </header>
            {editing && draft ? (
              <form
                className="fields"
                onSubmit={(event) => {
                  event.preventDefault();
                  void save();
                }}
              >
                {FIELDS.map((field) => (
                  <label key={field.key}>
                    {field.label}
                    <input
                      value={String(draft[field.key] ?? "")}
                      onChange={(event) => setDraft({ ...draft, [field.key]: event.target.value })}
                    />
                  </label>
                ))}
                <button type="submit" className="primary">
                  Save
                </button>
              </form>
            ) : (
              <dl className="facts">
                {FIELDS.filter((field) => field.key !== "given_name" && field.key !== "family_name").map((field) => (
                  <div key={field.key}>
                    <dt>{field.label}</dt>
                    <dd>{active[field.key] ? String(active[field.key]) : "—"}</dd>
                  </div>
                ))}
              </dl>
            )}
            {!active.shared_cv && (
              <button type="button" className="danger" onClick={() => setConfirming(true)}>
                Remove
              </button>
            )}
          </>
        )}
      </div>
      {confirming && active && (
        <Modal title="Remove person" onClose={() => setConfirming(false)}>
          <p>Remove {personName(active)} and that person’s applications?</p>
          <button type="button" className="danger" onClick={() => void remove()}>
            Remove
          </button>
        </Modal>
      )}
    </section>
  );
}
