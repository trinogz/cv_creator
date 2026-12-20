import { useEffect, useRef, useState } from "react";
import { rpc } from "../api";
import { lastCompiled } from "../format";
import { orderSkills } from "../skills";

type PdfState = "current" | "stale" | "missing";

const DEFAULT_ROLE = "python_web_developer";
const DEFAULT_LANG = "en";

interface CvRole {
  slug: string;
  names: Record<string, string>;
}

interface CvCatalog {
  person: { given_name: string; family_name: string };
  roles: CvRole[];
  languages: Array<{ code: string; name: string }>;
}

interface CvActivity {
  index: number;
  kind: string;
  body: string;
  skills?: string[];
  skill?: string;
  enabled: boolean;
}

function activitySkills(activity: CvActivity): string[] {
  if (Array.isArray(activity.skills)) return activity.skills.filter(Boolean);
  return activity.skill ? [activity.skill] : [];
}

interface CvSkill {
  name: string;
  enabled: boolean;
}

function asSkill(skill: CvSkill | string): CvSkill {
  if (typeof skill === "string") return { name: skill, enabled: true };
  return { name: skill.name, enabled: skill.enabled !== false };
}

interface CvJob {
  sort_order: number;
  company: string;
  title: string;
  location: string | null;
  start_date: string;
  end_date: string | null;
  skills: CvSkill[];
  activities: CvActivity[];
}

interface CvView {
  tagline: string;
  headline: string;
  skills: CvSkill[];
  jobs: CvJob[];
  template_jobs?: CvJob[];
  pdf_ready: boolean;
  pdf_state?: PdfState;
  pdf_compiled_on?: string | null;
  pdf_url: string;
}

export function CvSection() {
  const [catalog, setCatalog] = useState<CvCatalog | null>(null);
  const [role, setRole] = useState(DEFAULT_ROLE);
  const [lang, setLang] = useState(DEFAULT_LANG);
  const [view, setView] = useState<CvView | null>(null);
  const [pdfState, setPdfState] = useState<PdfState>("missing");
  const [compiledOn, setCompiledOn] = useState<string | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    rpc<CvCatalog>("cv_catalog")
      .then((next) => {
        if (cancelled) return;
        setCatalog(next);
        const roleSlug = next.roles.some((item) => item.slug === DEFAULT_ROLE)
          ? DEFAULT_ROLE
          : (next.roles[0]?.slug ?? "");
        const language = next.languages.some((item) => item.code === DEFAULT_LANG)
          ? DEFAULT_LANG
          : (next.languages[0]?.code ?? "");
        setRole(roleSlug);
        setLang(language);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not load the CV.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    if (!role || !lang) return;
    let cancelled = false;
    rpc<CvView>("cv_view", { role, lang })
      .then((next) => {
        if (cancelled) return;
        setView(next);
        notePdf(next);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not open that CV.");
      });
    return () => {
      cancelled = true;
    };
  }, [role, lang]);

  function notePdf(next: Pick<CvView, "pdf_ready" | "pdf_state" | "pdf_compiled_on" | "pdf_url">) {
    setPdfState(next.pdf_state ?? (next.pdf_ready ? "stale" : "missing"));
    setCompiledOn(next.pdf_compiled_on ?? null);
  }

  async function compile() {
    setCompiling(true);
    setError(null);
    try {
      const next = await rpc<CvView>("cv_compile", { role, lang });
      notePdf(next);
      setView((current) =>
        current
          ? {
              ...current,
              pdf_ready: next.pdf_ready,
              pdf_state: next.pdf_state,
              pdf_compiled_on: next.pdf_compiled_on,
              pdf_url: next.pdf_url,
            }
          : current,
      );
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not compile the CV.");
    } finally {
      setCompiling(false);
    }
  }

  async function saveActivity(params: Record<string, unknown>) {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_activity", { role, lang, ...params });
      setView(next);
      notePdf(next);
      return true;
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save that description.");
      return false;
    }
  }

  async function save(params: Record<string, unknown>) {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_skills", { role, lang, ...params });
      setView(next);
      notePdf(next);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save that skill.");
    }
  }

  function openPdf() {
    const url = view?.pdf_url || `/cv/${role}/${lang}.pdf`;
    window.open(url, "_blank", "noopener");
  }

  const person = [catalog?.person.given_name, catalog?.person.family_name].filter(Boolean).join(" ");
  const compiledLabel = pdfState === "missing" || !compiledOn ? "" : lastCompiled(compiledOn);

  return (
    <section className="cv" aria-label="CV">
      <header className="cv-head">
        <div>
          <h2>{person || "CV"}</h2>
          <p>{view?.tagline}</p>
        </div>
      </header>
      {error && <p role="alert">{error}</p>}
      <form className="cv-form" onSubmit={(event) => event.preventDefault()}>
        <div className="cv-controls">
          <label>
            <span className="cv-label">Role</span>
            <select aria-label="Role" value={role} onChange={(event) => setRole(event.target.value)}>
              {catalog?.roles.map((item) => (
                <option key={item.slug} value={item.slug}>
                  {item.names[lang] || item.slug}
                </option>
              ))}
            </select>
          </label>
          <label>
            <span className="cv-label">Language</span>
            <select aria-label="Language" value={lang} onChange={(event) => setLang(event.target.value)}>
              {catalog?.languages.map((item) => (
                <option key={item.code} value={item.code}>
                  {item.name}
                </option>
              ))}
            </select>
          </label>
          <button
            type="button"
            className={`pdf-button ${pdfState}`}
            aria-label={compiling ? "Compiling CV" : pdfState === "current" ? "Open PDF" : "Compile CV"}
            title={compiledLabel || undefined}
            onClick={() => void (pdfState === "current" && !compiling ? openPdf() : compile())}
            disabled={!role || !lang || compiling}
          >
            <PdfIcon />
            {compiledLabel && <span className="pdf-last">{compiledLabel}</span>}
          </button>
        </div>
        <div>
          <span className="cv-label">Skills for this role</span>
          <SkillEditor
            skills={(view?.skills ?? []).map(asSkill)}
            addLabel="Add a skill for this role"
            onAdd={(name) => save({ scope: "role", op: "add", name })}
            onRemove={(name) => save({ scope: "role", op: "remove", name })}
            onRename={(name, newName) => save({ scope: "role", op: "rename", name, new_name: newName })}
          />
        </div>
        <div className="cv-jobs">
          {view?.jobs.map((job) => (
            <article key={job.sort_order} className="cv-job">
              <header>
                <strong>{job.title}</strong>
                <span>{job.company}</span>
              </header>
              <p className="hint">
                {job.start_date}
                {job.end_date ? ` – ${job.end_date}` : " – present"}
                {job.location ? ` · ${job.location}` : ""}
              </p>
              <SkillEditor
                skills={job.skills.map(asSkill)}
                addLabel={`Add a skill for ${job.title}`}
                onAdd={(name) => {
                  const current = job.skills.map(asSkill).map((skill) => skill.name);
                  if (current.includes(name)) return;
                  save({ scope: "job", sort_order: job.sort_order, skills: [...current, name] });
                }}
                onRemove={(name) =>
                  save({
                    scope: "job",
                    sort_order: job.sort_order,
                    skills: job.skills.map(asSkill).map((skill) => skill.name).filter((skill) => skill !== name),
                  })
                }
                onRename={(name, newName) =>
                  save({
                    scope: "job",
                    sort_order: job.sort_order,
                    skills: job.skills.map(asSkill).map((skill) => (skill.name === name ? newName : skill.name)),
                  })
                }
              />
              <ActivityList
                job={{ ...job, skills: job.skills.map(asSkill) }}
                onChange={(params) => saveActivity({ sort_order: job.sort_order, ...params })}
              />
            </article>
          ))}
        </div>
      </form>
      <section className="cv-preview" aria-label="LaTeX preview">
        <h3>Preview</h3>
        <p className="cv-headline">{view?.tagline}</p>
        {view?.headline && <p>{view.headline}</p>}
        {(view?.jobs ?? []).map((job) => {
          const included = job.activities.filter((activity) => activity.enabled !== false);
          const skills = job.skills.map(asSkill).filter((skill) => skill.enabled).map((skill) => skill.name);
          return (
            <article key={job.sort_order}>
              <header>
                <strong>{job.title}</strong>
                <span>{job.company}</span>
              </header>
              <p className="hint">
                {job.start_date}
                {job.end_date ? ` – ${job.end_date}` : " – present"}
                {job.location ? ` · ${job.location}` : ""}
              </p>
              {skills.length > 0 && <p className="preview-skills">{skills.join(", ")}</p>}
              <ul>
                {included.map((activity) => (
                  <li key={activity.index} className={activity.kind === "heading" ? "cv-heading" : undefined}>
                    {activity.body}
                  </li>
                ))}
              </ul>
            </article>
          );
        })}
      </section>
    </section>
  );
}

function SkillEditor({
  skills,
  addLabel,
  onAdd,
  onRemove,
  onRename,
}: {
  skills: CvSkill[];
  addLabel: string;
  onAdd: (name: string) => void;
  onRemove: (name: string) => void;
  onRename: (name: string, newName: string) => void;
}) {
  const [editing, setEditing] = useState<string | null>(null);
  const [adding, setAdding] = useState(false);
  const [draft, setDraft] = useState("");
  const skipAdd = useRef(false);
  const committingAdd = useRef(false);

  function commitRename(name: string) {
    const next = draft.trim();
    setEditing(null);
    if (!next || next === name) return;
    onRename(name, next);
  }

  function commitAdd() {
    if (skipAdd.current) {
      skipAdd.current = false;
      setAdding(false);
      setDraft("");
      return;
    }
    if (committingAdd.current) return;
    committingAdd.current = true;
    const next = draft.trim();
    setAdding(false);
    setDraft("");
    if (!next || skills.some((skill) => skill.name === next)) return;
    onAdd(next);
  }

  return (
    <div className="skill-list">
      {skills.map((skill) =>
        editing === skill.name ? (
          <input
            key={skill.name}
            className="skill-input"
            aria-label={`Edit ${skill.name}`}
            value={draft}
            autoFocus
            onChange={(event) => setDraft(event.target.value)}
            onBlur={() => commitRename(skill.name)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                commitRename(skill.name);
              }
              if (event.key === "Escape") setEditing(null);
            }}
          />
        ) : (
          <span key={skill.name} className="skill">
            <button
              type="button"
              className="skill-name"
              onClick={() => {
                setEditing(skill.name);
                setDraft(skill.name);
              }}
            >
              {skill.name}
            </button>
            <button type="button" className="skill-remove" aria-label={`Remove ${skill.name}`} onClick={() => onRemove(skill.name)}>
              ×
            </button>
          </span>
        ),
      )}
      {adding ? (
        <input
          className="skill-input"
          aria-label={addLabel}
          value={draft}
          autoFocus
          placeholder="Skill"
          onChange={(event) => setDraft(event.target.value)}
          onBlur={commitAdd}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              commitAdd();
            }
            if (event.key === "Escape") {
              skipAdd.current = true;
              (event.target as HTMLInputElement).blur();
            }
          }}
        />
      ) : (
        <button type="button" className="skill-add" aria-label={addLabel} onClick={() => { committingAdd.current = false; setAdding(true); }}>
          +
        </button>
      )}
    </div>
  );
}

function ActivityList({
  job,
  onChange,
}: {
  job: CvJob;
  onChange: (params: Record<string, unknown>) => Promise<boolean>;
}) {
  const [body, setBody] = useState("");
  const [picked, setPicked] = useState<string[]>([]);
  const [created, setCreated] = useState<string[]>([]);
  const [openKey, setOpenKey] = useState<number | "new" | null>(null);
  const names = job.skills.map((item) => item.name);
  const choices = [...names, ...created.filter((name) => !names.includes(name))];

  function attach(activity: CvActivity, next: string[]) {
    void onChange({ op: "attach", index: activity.index, skills: next });
  }

  function createSkill(name: string) {
    const next = name.trim().replace(/\s+/g, " ");
    if (!next) return;
    const existing = choices.find((item) => item.toLowerCase() === next.toLowerCase());
    const value = existing ?? next;
    if (!existing) setCreated((current) => [...current, value]);
    setPicked((current) => (current.includes(value) ? current : [...current, value]));
  }

  async function add() {
    const text = body.trim();
    if (!text || picked.length === 0) return;
    const saved = await onChange({ op: "add", body: text, skills: picked });
    if (!saved) return;
    setBody("");
    setPicked([]);
    setCreated([]);
    setOpenKey(null);
  }

  return (
    <div className="activity-block">
      <ul className="activity-list">
        {job.activities.map((activity) => {
          const attached = activitySkills(activity);
          return (
            <li key={activity.index} className={activity.enabled === false ? "off" : undefined}>
              <div className="activity-line">
                {activity.kind !== "heading" && (
                  <input
                    type="checkbox"
                    checked={activity.enabled !== false}
                    aria-label={activity.enabled !== false ? `Hide description: ${activity.body}` : `Show description: ${activity.body}`}
                    onChange={() =>
                      onChange({ op: activity.enabled !== false ? "disable" : "enable", index: activity.index })
                    }
                  />
                )}
                <span className={activity.kind === "heading" ? "cv-heading" : undefined}>{activity.body}</span>
                {activity.kind !== "heading" && (
                  <SkillPicker
                    names={orderSkills(names, activity.body)}
                    selected={attached}
                    open={openKey === activity.index}
                    label={`Skills for: ${activity.body}`}
                    onOpen={() => setOpenKey(openKey === activity.index ? null : activity.index)}
                    onChange={(next) => attach(activity, next)}
                  />
                )}
              </div>
            </li>
          );
        })}
      </ul>
      <div className="activity-add">
        <input
          aria-label={`Add a description for ${job.company}`}
          placeholder="Add a description"
          value={body}
          onChange={(event) => setBody(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === "Enter") {
              event.preventDefault();
              void add();
            }
          }}
        />
        <SkillPicker
          names={orderSkills(choices, body)}
          selected={picked}
          open={openKey === "new"}
          label={`Skills for the new description at ${job.company}`}
          onOpen={() => setOpenKey(openKey === "new" ? null : "new")}
          onChange={setPicked}
          onCreate={createSkill}
        />
        <button type="button" className="ghost" disabled={!body.trim() || picked.length === 0} onClick={() => void add()}>
          Add
        </button>
      </div>
    </div>
  );
}

function SkillPicker({
  names,
  selected,
  open,
  label,
  onOpen,
  onChange,
  onCreate,
}: {
  names: string[];
  selected: string[];
  open: boolean;
  label: string;
  onOpen: () => void;
  onChange: (next: string[]) => void;
  onCreate?: (name: string) => void;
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
              return (
                <button
                  key={name}
                  type="button"
                  className={checked ? "on" : undefined}
                  aria-pressed={checked}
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
              aria-label="New skill"
              placeholder="New skill"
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

function PdfIcon() {
  return (
    <svg viewBox="0 0 24 24" width="22" height="22" aria-hidden="true">
      <path
        fill="currentColor"
        d="M6 2h8.2L20 7.8V20a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V4a2 2 0 0 1 2-2zm7 1.5V8h4.5L13 3.5zM7.2 17.5v-5h1.5c.9 0 1.4.5 1.4 1.2 0 .7-.5 1.2-1.4 1.2H8.3v2.6H7.2zm1.1-3.5h.3c.4 0 .6-.2.6-.5s-.2-.5-.6-.5h-.3v1zm2.3 3.5v-5h1.6c1.2 0 2 .7 2 2.5s-.8 2.5-2 2.5h-1.6zm1.1-1.1h.4c.6 0 .9-.4.9-1.4s-.3-1.4-.9-1.4h-.4v2.8zM16 17.5v-5h3.1v1h-2v.9h1.8v1H17.1v2.1H16z"
      />
    </svg>
  );
}
