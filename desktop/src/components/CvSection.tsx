import { useEffect, useRef, useState } from "react";
import { rpc } from "../api";
import { lastCompiled } from "../format";
import { orderSkills } from "../skills";
import { SkillPicker } from "./SkillPicker";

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

interface TemplateChoice {
  id: string;
  name: string;
  ready: boolean;
}

interface TemplateCatalog {
  selected: string;
  templates: TemplateChoice[];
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

function roleLabel(item: CvRole, role: string, lang: string, formRole: string): string {
  if (item.slug === role && formRole.trim()) return formRole.trim();
  return item.names[lang] || item.slug;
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

interface CvEducation {
  index: number;
  period: string;
  title: string;
  detail: string;
}

interface CvView {
  tagline: string;
  headline: string;
  skills: CvSkill[];
  jobs: CvJob[];
  education?: CvEducation[];
  pdf_ready: boolean;
  pdf_state?: PdfState;
  pdf_compiled_on?: string | null;
  pdf_url: string;
}

export function CvSection() {
  const [catalog, setCatalog] = useState<CvCatalog | null>(null);
  const [templates, setTemplates] = useState<TemplateCatalog | null>(null);
  const [role, setRole] = useState("");
  const [lang, setLang] = useState("");
  const [view, setView] = useState<CvView | null>(null);
  const [pdfState, setPdfState] = useState<PdfState>("missing");
  const [compiledOn, setCompiledOn] = useState<string | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [editingHeader, setEditingHeader] = useState(false);
  const [taglineDraft, setTaglineDraft] = useState("");
  const [headlineDraft, setHeadlineDraft] = useState("");
  const headlineRef = useRef<HTMLTextAreaElement>(null);
  const [editingEducation, setEditingEducation] = useState(false);
  const [educationDraft, setEducationDraft] = useState<CvEducation[]>([]);
  const [newEducation, setNewEducation] = useState({ period: "", title: "", detail: "" });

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
    rpc<TemplateCatalog>("list_templates")
      .then((next) => {
        if (!cancelled) setTemplates(next);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not load templates.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  useEffect(() => {
    setEditingHeader(false);
    setEditingEducation(false);
  }, [role, lang]);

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

  async function chooseTemplate(id: string) {
    const choice = templates?.templates.find((item) => item.id === id);
    if (!choice?.ready) return;
    setError(null);
    try {
      setTemplates(await rpc<TemplateCatalog>("select_template", { id }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not use that template.");
    }
  }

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

  function markHeadline(mark: string) {
    const field = headlineRef.current;
    const start = field?.selectionStart ?? headlineDraft.length;
    const end = field?.selectionEnd ?? headlineDraft.length;
    const selected = headlineDraft.slice(start, end);
    const next = `${headlineDraft.slice(0, start)}${mark}${selected}${mark}${headlineDraft.slice(end)}`;
    setHeadlineDraft(next);
    window.requestAnimationFrame(() => {
      field?.focus();
      field?.setSelectionRange(start + mark.length, end + mark.length);
    });
  }

  async function saveCopy() {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_copy", {
        role,
        lang,
        tagline: taglineDraft,
        headline: headlineDraft,
      });
      setView(next);
      notePdf(next);
      setCatalog((current) =>
        current
          ? {
              ...current,
              roles: current.roles.map((item) =>
                item.slug === role ? { ...item, names: { ...item.names, [lang]: next.tagline } } : item,
              ),
            }
          : current,
      );
      setEditingHeader(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the header.");
    }
  }

  async function saveEducation(entry: CvEducation) {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_education", {
        role,
        lang,
        op: "update",
        index: entry.index,
        period: entry.period,
        title: entry.title,
        detail: entry.detail,
      });
      setView(next);
      notePdf(next);
      setEducationDraft(next.education ?? []);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save that education.");
    }
  }

  async function addEducation() {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_education", {
        role,
        lang,
        op: "add",
        period: newEducation.period,
        title: newEducation.title,
        detail: newEducation.detail,
      });
      setView(next);
      notePdf(next);
      setEducationDraft(next.education ?? []);
      setNewEducation({ period: "", title: "", detail: "" });
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not add that education.");
    }
  }

  async function removeEducation(index: number) {
    setError(null);
    try {
      const next = await rpc<CvView>("cv_save_education", { role, lang, op: "remove", index });
      setView(next);
      notePdf(next);
      setEducationDraft(next.education ?? []);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not remove that education.");
    }
  }

  const person = [catalog?.person.given_name, catalog?.person.family_name].filter(Boolean).join(" ");
  const compiledLabel = pdfState === "missing" || !compiledOn ? "" : lastCompiled(compiledOn);

  return (
    <section className="cv" aria-label="CV">
      <div className="cv-controls">
        <label>
          <span className="cv-label">Role</span>
          <select aria-label="Role" value={role} onChange={(event) => setRole(event.target.value)}>
            {catalog?.roles.map((item) => (
              <option key={item.slug} value={item.slug}>
                {roleLabel(item, role, lang, editingHeader ? taglineDraft : (view?.tagline ?? ""))}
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
        <label>
          <span className="cv-label">Template</span>
          <select
            aria-label="Template"
            value={templates?.selected ?? ""}
            onChange={(event) => void chooseTemplate(event.target.value)}
          >
            {(templates?.templates ?? []).map((item) => (
              <option key={item.id} value={item.id} disabled={!item.ready}>
                {item.ready ? item.name : `${item.name} (not connected yet)`}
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
      <header className={editingHeader ? "cv-head editing" : "cv-head"}>
        <div>
          <h2>{person || "CV"}</h2>
          {editingHeader ? (
            <div className="cv-header-edit">
              <label>
                <span className="cv-label">Header</span>
                <input aria-label="Header" value={taglineDraft} onChange={(event) => setTaglineDraft(event.target.value)} />
              </label>
              <label>
                <span className="cv-label">Pickup paragraph</span>
                <div className="cv-format">
                  <button type="button" className="bold" aria-label="Bold" onClick={() => markHeadline("**")}>
                    B
                  </button>
                  <button type="button" className="cursive" aria-label="Cursive" onClick={() => markHeadline("*")}>
                    I
                  </button>
                </div>
                <textarea
                  ref={headlineRef}
                  aria-label="Pickup paragraph"
                  value={headlineDraft}
                  onChange={(event) => setHeadlineDraft(event.target.value)}
                />
              </label>
              <div className="cv-edit-actions">
                <button type="button" className="primary" onClick={() => void saveCopy()}>
                  Save
                </button>
                <button type="button" className="ghost" onClick={() => setEditingHeader(false)}>
                  Cancel
                </button>
              </div>
            </div>
          ) : (
            <>
              <p>{view?.tagline}</p>
              {view?.headline && (
                <p className="cv-pickup">
                  <RichText text={view.headline} />
                </p>
              )}
            </>
          )}
        </div>
        {view && !editingHeader && (
          <button
            type="button"
            className="icon-button"
            aria-label="Edit header"
            onClick={() => {
              setTaglineDraft(view.tagline);
              setHeadlineDraft(view.headline);
              setEditingHeader(true);
            }}
          >
            ✎
          </button>
        )}
      </header>
      {error && <p role="alert">{error}</p>}
      <form className="cv-form" onSubmit={(event) => event.preventDefault()}>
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
        <section className="cv-education" aria-label="Education">
          <header className="detail-title">
            <h3>Education</h3>
            <button
              type="button"
              className="icon-button"
              aria-label={editingEducation ? "Close education editor" : "Edit education"}
              onClick={() => {
                setEducationDraft(view?.education ?? []);
                setEditingEducation((value) => !value);
              }}
            >
              {editingEducation ? "×" : "✎"}
            </button>
          </header>
          {editingEducation ? (
            <div className="cv-education-edit">
              {educationDraft.map((entry) => (
                <div key={entry.index} className="cv-education-row">
                  <input
                    aria-label="Education period"
                    value={entry.period}
                    onChange={(event) =>
                      setEducationDraft((rows) =>
                        rows.map((row) => (row.index === entry.index ? { ...row, period: event.target.value } : row)),
                      )
                    }
                  />
                  <input
                    aria-label="Education title"
                    value={entry.title}
                    onChange={(event) =>
                      setEducationDraft((rows) =>
                        rows.map((row) => (row.index === entry.index ? { ...row, title: event.target.value } : row)),
                      )
                    }
                  />
                  <input
                    aria-label="Education detail"
                    value={entry.detail}
                    onChange={(event) =>
                      setEducationDraft((rows) =>
                        rows.map((row) => (row.index === entry.index ? { ...row, detail: event.target.value } : row)),
                      )
                    }
                  />
                  <button type="button" className="ghost" onClick={() => void saveEducation(entry)}>
                    Save
                  </button>
                  <button type="button" className="ghost" onClick={() => void removeEducation(entry.index)}>
                    Remove
                  </button>
                </div>
              ))}
              <div className="cv-education-row">
                <input
                  aria-label="New education period"
                  placeholder="Period"
                  value={newEducation.period}
                  onChange={(event) => setNewEducation({ ...newEducation, period: event.target.value })}
                />
                <input
                  aria-label="New education title"
                  placeholder="Title"
                  value={newEducation.title}
                  onChange={(event) => setNewEducation({ ...newEducation, title: event.target.value })}
                />
                <input
                  aria-label="New education detail"
                  placeholder="School"
                  value={newEducation.detail}
                  onChange={(event) => setNewEducation({ ...newEducation, detail: event.target.value })}
                />
                <button type="button" className="primary" onClick={() => void addEducation()}>
                  Add
                </button>
              </div>
            </div>
          ) : (
            <ul className="cv-education-list">
              {(view?.education ?? []).map((entry) => (
                <li key={entry.index}>
                  <strong>{entry.title}</strong>
                  <span>{entry.period}</span>
                  {entry.detail && <span>{entry.detail}</span>}
                </li>
              ))}
            </ul>
          )}
        </section>
      </form>
    </section>
  );
}

function RichText({ text }: { text: string }) {
  const pattern = /\*\*\*(.+?)\*\*\*|\*\*(.+?)\*\*|\*(.+?)\*/g;
  const nodes: Array<string | { bold?: boolean; cursive?: boolean; text: string }> = [];
  let cursor = 0;
  for (const match of text.matchAll(pattern)) {
    const start = match.index ?? 0;
    if (start > cursor) nodes.push(text.slice(cursor, start));
    if (match[1]) nodes.push({ bold: true, cursive: true, text: match[1] });
    else if (match[2]) nodes.push({ bold: true, text: match[2] });
    else nodes.push({ cursive: true, text: match[3] ?? "" });
    cursor = start + match[0].length;
  }
  if (cursor < text.length) nodes.push(text.slice(cursor));
  return (
    <>
      {nodes.map((node, index) => {
        if (typeof node === "string") return <span key={index}>{node}</span>;
        if (node.bold && node.cursive) {
          return (
            <strong key={index}>
              <em>{node.text}</em>
            </strong>
          );
        }
        if (node.bold) return <strong key={index}>{node.text}</strong>;
        return <em key={index}>{node.text}</em>;
      })}
    </>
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
    if (!text) return;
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
        <button type="button" className="ghost" disabled={!body.trim()} onClick={() => void add()}>
          Add
        </button>
      </div>
    </div>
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
