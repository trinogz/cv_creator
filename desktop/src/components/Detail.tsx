import { useEffect, useId, useState, type FormEvent } from "react";
import { rpc } from "../api";
import {
  CHANCE_LABELS,
  EVENT_LABELS,
  EVENT_TYPES,
  STATUS_LABELS,
  companyLabel,
  formatCompensation,
  formatDate,
  toDraft,
} from "../format";
import type { Application, Draft, TimelineEvent } from "../types";
import { Modal } from "./Modal";
import { PlatformSelect } from "./PlatformSelect";

interface DetailProps {
  application: Application;
  sources: string[];
  narrow: boolean;
  onBack: () => void;
  onReload: () => void;
  onDeleted: () => void;
  onFavorite: () => void;
}

export function Detail({ application, sources, narrow, onBack, onReload, onDeleted, onFavorite }: DetailProps) {
  const formId = useId();
  const [draft, setDraft] = useState<Draft>(() => toDraft(application));
  const [baseline, setBaseline] = useState<Draft>(() => toDraft(application));
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);
  const [eventType, setEventType] = useState("application_submitted");
  const [eventDate, setEventDate] = useState("");
  const [eventNotes, setEventNotes] = useState("");
  const [editingId, setEditingId] = useState<number | null>(null);
  const [confirmEventId, setConfirmEventId] = useState<number | null>(null);
  const [editing, setEditing] = useState(false);
  const [showHistory, setShowHistory] = useState(false);
  const [showEventForm, setShowEventForm] = useState(false);

  useEffect(() => {
    const next = toDraft(application);
    setDraft(next);
    setBaseline(next);
    setError(null);
    setEditingId(null);
    setEventType("application_submitted");
    setEventDate("");
    setEventNotes("");
    setConfirmEventId(null);
    setEditing(false);
    setShowHistory(false);
    setShowEventForm(false);
  }, [application.id, application.updated_at]);

  const dirty = JSON.stringify(draft) !== JSON.stringify(baseline);
  const compensationLabel = formatCompensation(application.compensation);

  function update<K extends keyof Draft>(key: K, value: Draft[K]) {
    setDraft((current) => ({ ...current, [key]: value }));
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setSaving(true);
    setError(null);
    try {
      await rpc("save_application", { id: application.id, ...draft });
      onReload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the application.");
    } finally {
      setSaving(false);
    }
  }

  async function remove() {
    setError(null);
    try {
      await rpc("delete_application", { id: application.id });
      onDeleted();
    } catch (caught) {
      setConfirming(false);
      setError(caught instanceof Error ? caught.message : "Could not delete the application.");
    }
  }

  async function saveEvent(event: FormEvent) {
    event.preventDefault();
    setError(null);
    try {
      const params: Record<string, unknown> = {
        application_id: application.id,
        event_type: eventType,
        occurred_on: eventDate,
        notes: eventNotes,
      };
      if (editingId != null) params.id = editingId;
      await rpc("save_event", params);
      onReload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the event.");
    }
  }

  function closeEventForm() {
    setShowEventForm(false);
    setEditingId(null);
    setEventType("application_submitted");
    setEventDate("");
    setEventNotes("");
  }

  function editEvent(item: TimelineEvent) {
    setEditingId(item.id);
    setEventType(item.event_type);
    setEventDate(item.occurred_on);
    setEventNotes(item.notes);
    setConfirmEventId(null);
    setShowEventForm(true);
  }

  async function removeEvent(id: number) {
    setError(null);
    try {
      await rpc("delete_event", { id });
      onReload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not delete the event.");
    }
  }

  return (
    <article className="detail">
      {narrow && (
        <button type="button" className="ghost back" onClick={onBack}>
          Back to list
        </button>
      )}
      <div className="detail-title">
        <h2>{application.title}</h2>
        <button
          type="button"
          className="icon-button"
          aria-label={editing ? "Close editor" : "Edit application"}
          onClick={() => {
            if (editing) {
              setDraft(baseline);
              setEditing(false);
            } else {
              setEditing(true);
            }
          }}
        >
          {editing ? <CloseIcon /> : <PencilIcon />}
        </button>
        <button
          type="button"
          className={application.favorite ? "star on" : "star"}
          aria-pressed={application.favorite}
          aria-label={application.favorite ? "Remove favorite" : "Favorite this application"}
          onClick={onFavorite}
          disabled={dirty}
        >
          <StarIcon filled={application.favorite} />
        </button>
      </div>
      <p className="company">{companyLabel(application.company_name)}</p>
      <div className="stage">
        <button
          type="button"
          className="current-status"
          aria-expanded={showHistory}
          onClick={() => setShowHistory((open) => !open)}
        >
          <span className="status" data-status={application.status}>
            {STATUS_LABELS[application.status] ?? application.status}
          </span>
          <time dateTime={application.last_event_on ?? undefined}>{formatDate(application.last_event_on)}</time>
        </button>
        <button
          type="button"
          className="icon-button add-event"
          aria-label={showEventForm ? "Close event form" : "Add event"}
          aria-expanded={showEventForm}
          onClick={() => {
            if (showEventForm) closeEventForm();
            else setShowEventForm(true);
          }}
        >
          {showEventForm ? <CloseIcon /> : <PlusIcon />}
        </button>
      </div>
      {(showHistory || showEventForm) && (
        <div className="stage-nest">
          {showHistory && (
            <>
              {application.events.length === 0 && <p>No events yet.</p>}
              <ol>
                {application.events.map((item) => (
                  <li key={item.id} className="event">
                    <div className="event-main">
                      <strong>{EVENT_LABELS[item.event_type] ?? item.event_type}</strong>
                      <time dateTime={item.occurred_on}>{formatDate(item.occurred_on)}</time>
                    </div>
                    {item.notes && <p>{item.notes}</p>}
                    <div className="event-actions">
                      {confirmEventId === item.id ? (
                        <>
                          <button
                            type="button"
                            className="icon-button danger"
                            aria-label="Confirm delete"
                            onClick={() => void removeEvent(item.id)}
                          >
                            <CheckIcon />
                          </button>
                          <button
                            type="button"
                            className="icon-button"
                            aria-label="Cancel"
                            onClick={() => setConfirmEventId(null)}
                          >
                            <CloseIcon />
                          </button>
                        </>
                      ) : (
                        <>
                          <button
                            type="button"
                            className="icon-button"
                            aria-label="Edit event"
                            onClick={() => editEvent(item)}
                            disabled={dirty}
                          >
                            <PencilIcon />
                          </button>
                          <button
                            type="button"
                            className="icon-button"
                            aria-label="Delete event"
                            onClick={() => setConfirmEventId(item.id)}
                            disabled={dirty}
                          >
                            <TrashIcon />
                          </button>
                        </>
                      )}
                    </div>
                  </li>
                ))}
              </ol>
            </>
          )}
          {showEventForm && (
            <form className="event-form" onSubmit={(event) => void saveEvent(event)}>
              <fieldset disabled={dirty}>
                <legend className="visually-hidden">{editingId == null ? "Add event" : "Edit event"}</legend>
                {dirty && <p className="hint">Save the application before changing the timeline.</p>}
                <label>
                  Event
                  <select value={eventType} onChange={(event) => setEventType(event.target.value)}>
                    {EVENT_TYPES.map((value) => (
                      <option key={value} value={value}>
                        {EVENT_LABELS[value]}
                      </option>
                    ))}
                  </select>
                </label>
                <label>
                  Date
                  <input
                    type="date"
                    required
                    value={eventDate}
                    onChange={(event) => setEventDate(event.target.value)}
                  />
                </label>
                <label>
                  Notes
                  <textarea
                    rows={2}
                    value={eventNotes}
                    onChange={(event) => setEventNotes(event.target.value)}
                  />
                </label>
                <div className="actions">
                  {editingId != null && (
                    <button
                      type="button"
                      className="ghost"
                      onClick={() => {
                        setEditingId(null);
                        setEventNotes("");
                        setEventDate("");
                      }}
                    >
                      Cancel edit
                    </button>
                  )}
                  <button type="submit" className="ghost">
                    {editingId == null ? "Add event" : "Update event"}
                  </button>
                </div>
              </fieldset>
            </form>
          )}
        </div>
      )}
      <LetterLinks application={application} onReload={onReload} onError={setError} />
      {!editing && (
        <dl className="facts">
          <Fact label="Recruiter" value={application.recruiter_name} />
          <Fact label="Platform" value={application.source} />
          <Fact label="Employment type" value={application.employment_type} />
          <Fact label="Chances" value={application.chances ? CHANCE_LABELS[application.chances] : ""} />
          <Fact label="Compensation" value={application.compensation?.raw || compensationLabel} />
          <Fact label="Notes" value={application.notes} />
        </dl>
      )}
      {editing && <form id={formId} onSubmit={(event) => void onSubmit(event)} className="fields">
        <label>
          Company
          <input
            value={draft.company_name}
            onChange={(event) => update("company_name", event.target.value)}
            placeholder="Unknown if left blank"
          />
        </label>
        <label>
          Position
          <input
            required
            value={draft.title}
            onChange={(event) => update("title", event.target.value)}
          />
        </label>
        <label>
          Recruiter
          <input
            value={draft.recruiter_name}
            onChange={(event) => update("recruiter_name", event.target.value)}
          />
        </label>
        <label>
          Platform
          <PlatformSelect
            value={draft.source}
            sources={sources}
            onChange={(value) => update("source", value)}
          />
        </label>
        <label>
          Employment type
          <input
            value={draft.employment_type}
            onChange={(event) => update("employment_type", event.target.value)}
          />
        </label>
        <label>
          Chances
          <select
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
            value={draft.compensation_text}
            onChange={(event) => update("compensation_text", event.target.value)}
            placeholder="80-100k EUR/year"
          />
          {compensationLabel && compensationLabel !== draft.compensation_text && (
            <span className="hint">Read as {compensationLabel}</span>
          )}
        </label>
        <label>
          Notes
          <textarea
            rows={5}
            value={draft.notes}
            onChange={(event) => update("notes", event.target.value)}
          />
        </label>
      </form>}
      {error && <p role="alert">{error}</p>}
      {editing && (
        <div className="detail-actions">
          <button type="button" className="danger" onClick={() => setConfirming(true)}>
            Delete
          </button>
          <button type="submit" form={formId} className="primary" disabled={!dirty || saving}>
            {saving ? "Saving…" : "Save"}
          </button>
        </div>
      )}


      {confirming && (
        <Modal title="Delete this application?" onClose={() => setConfirming(false)}>
          <p>
            {application.title} and its timeline will be removed from this computer.
          </p>
          <div className="actions">
            <button type="button" className="ghost" onClick={() => setConfirming(false)}>
              Keep
            </button>
            <button type="button" className="danger" onClick={() => void remove()}>
              Delete
            </button>
          </div>
        </Modal>
      )}
    </article>
  );
}

function LetterLinks({
  application,
  onReload,
  onError,
}: {
  application: Application;
  onReload: () => void;
  onError: (message: string | null) => void;
}) {
  const [linking, setLinking] = useState(false);
  const letters = application.letters ?? [];

  async function toggle(lang: string, attached: boolean) {
    setLinking(true);
    onError(null);
    try {
      await rpc("set_letter_link", { application_id: application.id, lang, attached });
      onReload();
    } catch (caught) {
      onError(caught instanceof Error ? caught.message : "Could not attach that cover letter.");
    } finally {
      setLinking(false);
    }
  }

  return (
    <section className="letter-links" aria-label="Cover letters">
      <h3>Cover letter</h3>
      {letters.length === 0 ? (
        <p className="hint">Write a cover letter before attaching one.</p>
      ) : (
        <ul className="attach-list">
          {letters.map((letter) => (
            <li key={letter.lang}>
              <label>
                <input
                  type="checkbox"
                  checked={letter.attached}
                  disabled={linking}
                  aria-label={`Attach the ${letter.name} cover letter`}
                  onChange={(event) => void toggle(letter.lang, event.target.checked)}
                />
                <span>
                  <strong>{letter.name}</strong>
                  {letter.recipient ? <span className="hint">{letter.recipient}</span> : null}
                </span>
              </label>
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Fact({ label, value }: { label: string; value: string | null | undefined }) {
  return (
    <div>
      <dt>{label}</dt>
      <dd>{value?.trim() ? value : "—"}</dd>
    </div>
  );
}

function StarIcon({ filled }: { filled: boolean }) {
  return (
    <svg viewBox="0 0 24 24" width="18" height="18" aria-hidden="true">
      <path
        d="M12 3.2l2.4 5.1 5.6.7-4.1 3.8 1.1 5.5L12 15.8 7 18.3l1.1-5.5L4 9l5.6-.7L12 3.2z"
        fill={filled ? "currentColor" : "none"}
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function PencilIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path
        d="M4 16.5V20h3.5L19 8.5 15.5 5 4 16.5z"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function TrashIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path
        d="M5 7h14M9 7V5h6v2M8 7l.7 12h6.6L16 7"
        fill="none"
        stroke="currentColor"
        strokeWidth="1.6"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
    </svg>
  );
}

function CheckIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path d="M5 12.5l4.2 4.2L19 7.5" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function PlusIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path d="M12 5v14M5 12h14" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}

function CloseIcon() {
  return (
    <svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true">
      <path d="M7 7l10 10M17 7L7 17" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
    </svg>
  );
}
