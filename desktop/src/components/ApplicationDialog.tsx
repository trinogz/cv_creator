import { useState, type FormEvent } from "react";
import { Modal } from "./Modal";

export interface NewApplicationDraft {
  company_name: string;
  title: string;
  recruiter_name: string;
  employment_type: string;
  source: string;
  chances: string;
  compensation_text: string;
  notes: string;
  start: "applied" | "invitation";
  start_on: string;
}

export function emptyApplicationDraft(): NewApplicationDraft {
  return {
    company_name: "",
    title: "",
    recruiter_name: "",
    employment_type: "",
    source: "",
    chances: "",
    compensation_text: "",
    notes: "",
    start: "applied",
    start_on: todayInputValue(),
  };
}

interface ApplicationDialogProps {
  draft: NewApplicationDraft;
  onDraft: (draft: NewApplicationDraft) => void;
  onClose: () => void;
  onCreate: (payload: Record<string, unknown>) => Promise<void>;
}

export function ApplicationDialog({ draft, onDraft, onClose, onCreate }: ApplicationDialogProps) {
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  function update<K extends keyof NewApplicationDraft>(key: K, value: NewApplicationDraft[K]) {
    onDraft({ ...draft, [key]: value });
  }

  async function onSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await onCreate({
        company_name: draft.company_name,
        title: draft.title,
        recruiter_name: draft.recruiter_name,
        employment_type: draft.employment_type,
        source: draft.source,
        chances: draft.chances,
        compensation_text: draft.compensation_text,
        notes: draft.notes,
        applied_on: draft.start === "applied" ? draft.start_on : "",
        invitation_on: draft.start === "invitation" ? draft.start_on : "",
      });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the application.");
      setSaving(false);
    }
  }

  return (
    <Modal title="New application" onClose={onClose}>
      <form onSubmit={(event) => void onSubmit(event)}>
        <label>
          Company
          <input
            name="company_name"
            autoComplete="off"
            placeholder="Leave blank if unknown"
            value={draft.company_name}
            onChange={(event) => update("company_name", event.target.value)}
          />
        </label>
        <label>
          Position
          <input
            name="title"
            required
            autoComplete="off"
            value={draft.title}
            onChange={(event) => update("title", event.target.value)}
          />
        </label>
        <label>
          Recruiter
          <input
            name="recruiter_name"
            autoComplete="off"
            value={draft.recruiter_name}
            onChange={(event) => update("recruiter_name", event.target.value)}
          />
        </label>
        <label>
          Platform
          <input
            name="source"
            autoComplete="off"
            placeholder="LinkedIn, referral, company site"
            value={draft.source}
            onChange={(event) => update("source", event.target.value)}
          />
        </label>
        <label>
          Employment type
          <input
            name="employment_type"
            autoComplete="off"
            placeholder="Full-time, contract"
            value={draft.employment_type}
            onChange={(event) => update("employment_type", event.target.value)}
          />
        </label>
        <label>
          Chances
          <select
            name="chances"
            value={draft.chances}
            onChange={(event) => update("chances", event.target.value)}
          >
            <option value="">No assessment</option>
            <option value="low">Low</option>
            <option value="low_medium">Low/medium</option>
            <option value="medium">Medium</option>
            <option value="high">High</option>
          </select>
        </label>
        <label>
          Compensation
          <input
            name="compensation_text"
            autoComplete="off"
            placeholder="80-100k EUR/year"
            value={draft.compensation_text}
            onChange={(event) => update("compensation_text", event.target.value)}
          />
        </label>
        <label>
          Notes
          <textarea
            name="notes"
            rows={3}
            value={draft.notes}
            onChange={(event) => update("notes", event.target.value)}
          />
        </label>
        <fieldset>
          <legend>Start</legend>
          <p className="hint">A new application starts as applied or as an invitation. Rejection comes later.</p>
          <div className="choices">
            <label className="choice">
              <input
                type="radio"
                name="start"
                value="applied"
                checked={draft.start === "applied"}
                onChange={() => update("start", "applied")}
              />
              Applied
            </label>
            <label className="choice">
              <input
                type="radio"
                name="start"
                value="invitation"
                checked={draft.start === "invitation"}
                onChange={() => update("start", "invitation")}
              />
              Invitation
            </label>
          </div>
          <label>
            Date
            <input
              name="start_on"
              type="date"
              required
              value={draft.start_on}
              onChange={(event) => update("start_on", event.target.value)}
            />
          </label>
        </fieldset>
        {error && <p role="alert">{error}</p>}
        <div className="actions">
          <button type="button" className="ghost" onClick={onClose}>
            Cancel
          </button>
          <button type="submit" className="primary" disabled={saving}>
            {saving ? "Saving…" : "Save application"}
          </button>
        </div>
      </form>
    </Modal>
  );
}

function todayInputValue(): string {
  const now = new Date();
  const month = String(now.getMonth() + 1).padStart(2, "0");
  const day = String(now.getDate()).padStart(2, "0");
  return `${now.getFullYear()}-${month}-${day}`;
}
