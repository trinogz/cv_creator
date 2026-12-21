import { useEffect, useRef, useState } from "react";
import { rpc } from "../api";
import { lastCompiled } from "../format";
import { ApplicationSelect, applicationLabel, type ApplicationChoice } from "./ApplicationSelect";

type PdfState = "current" | "stale" | "missing";

interface LetterView {
  candidate: string;
  lang: string;
  languages: Array<{ code: string; name: string }>;
  recipient: string;
  dated_on: string;
  body: string;
  pdf_ready: boolean;
  pdf_state?: PdfState;
  pdf_compiled_on?: string | null;
  pdf_url: string;
  applications?: ApplicationChoice[];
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

interface LetterDraft {
  recipient: string;
  dated_on: string;
  body: string;
}

const emptyDraft: LetterDraft = {
  recipient: "",
  dated_on: "",
  body: "",
};

export function LetterSection() {
  const [lang, setLang] = useState("en");
  const [view, setView] = useState<LetterView | null>(null);
  const [templates, setTemplates] = useState<TemplateCatalog | null>(null);
  const [pdfState, setPdfState] = useState<PdfState>("missing");
  const [compiledOn, setCompiledOn] = useState<string | null>(null);
  const [compiling, setCompiling] = useState(false);
  const [editing, setEditing] = useState(false);
  const [linking, setLinking] = useState(false);
  const [draft, setDraft] = useState<LetterDraft>(emptyDraft);
  const [error, setError] = useState<string | null>(null);
  const bodyRef = useRef<HTMLTextAreaElement>(null);

  useEffect(() => {
    let cancelled = false;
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
    let cancelled = false;
    setEditing(false);
    rpc<LetterView>("letter_view", { lang })
      .then((next) => {
        if (cancelled) return;
        setView(next);
        notePdf(next);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not open the cover letter.");
      });
    return () => {
      cancelled = true;
    };
  }, [lang]);

  function notePdf(next: Pick<LetterView, "pdf_ready" | "pdf_state" | "pdf_compiled_on">) {
    setPdfState(next.pdf_state ?? (next.pdf_ready ? "stale" : "missing"));
    setCompiledOn(next.pdf_compiled_on ?? null);
  }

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

  async function compile() {
    setCompiling(true);
    setError(null);
    try {
      const next = await rpc<LetterView>("letter_compile", { lang });
      setView(next);
      notePdf(next);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not compile the cover letter.");
    } finally {
      setCompiling(false);
    }
  }

  async function save() {
    setError(null);
    try {
      const next = await rpc<LetterView>("letter_save", { lang, ...draft });
      setView(next);
      notePdf(next);
      setEditing(false);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not save the cover letter.");
    }
  }

  async function toggleApplication(applicationId: number, attached: boolean) {
    setLinking(true);
    setError(null);
    try {
      await rpc("set_letter_link", { application_id: applicationId, lang, attached });
      const next = await rpc<LetterView>("letter_view", { lang });
      setView(next);
      notePdf(next);
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not attach that application.");
    } finally {
      setLinking(false);
    }
  }

  function openPdf() {
    window.open(view?.pdf_url || `/letter/${lang}.pdf`, "_blank", "noopener");
  }

  function markBody(mark: string) {
    const field = bodyRef.current;
    const start = field?.selectionStart ?? draft.body.length;
    const end = field?.selectionEnd ?? draft.body.length;
    const selected = draft.body.slice(start, end) || "text";
    const next = `${draft.body.slice(0, start)}${mark}${selected}${mark}${draft.body.slice(end)}`;
    setDraft({ ...draft, body: next });
  }

  const compiledLabel = pdfState === "missing" || !compiledOn ? "" : lastCompiled(compiledOn);
  const languages = view?.languages ?? [{ code: "en", name: "English" }];

  return (
    <section className="cv" aria-label="Cover letter">
      <header className="cv-head">
        <div>
          <h2>Cover letter</h2>
          {view?.candidate && <p>{view.candidate}</p>}
        </div>
        {view && !editing && (
          <button
            type="button"
            className="icon-button"
            aria-label="Edit cover letter"
            onClick={() => {
              setDraft({
                recipient: view.recipient,
                dated_on: view.dated_on || todayLetterDate(),
                body: view.body,
              });
              setEditing(true);
            }}
          >
            ✎
          </button>
        )}
      </header>
      {error && <p role="alert">{error}</p>}
      <form className="cv-form" onSubmit={(event) => event.preventDefault()}>
        <LetterApplications
          written={Boolean(view && (view.recipient.trim() || view.body.trim()))}
          applications={view?.applications ?? []}
          disabled={linking}
          onToggle={(id, attached) => void toggleApplication(id, attached)}
        />
        <div className="cv-controls">
          <label>
            <span className="cv-label">Language</span>
            <select aria-label="Language" value={lang} onChange={(event) => setLang(event.target.value)}>
              {languages.map((item) => (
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
            aria-label={compiling ? "Compiling letter" : pdfState === "current" ? "Open letter PDF" : "Compile letter"}
            title={compiledLabel || undefined}
            onClick={() => void (pdfState === "current" && !compiling ? openPdf() : compile())}
            disabled={!lang || compiling}
          >
            <PdfIcon />
            {compiledLabel && <span className="pdf-last">{compiledLabel}</span>}
          </button>
        </div>
        {editing ? (
          <div className="letter-edit">
            <label>
              <span className="cv-label">Recipient</span>
              <input
                aria-label="Recipient"
                value={draft.recipient}
                onChange={(event) => setDraft({ ...draft, recipient: event.target.value })}
              />
            </label>
            <label>
              <span className="cv-label">Date</span>
              <input
                aria-label="Date"
                value={draft.dated_on}
                onChange={(event) => setDraft({ ...draft, dated_on: event.target.value })}
              />
            </label>
            <label>
              <span className="cv-label">Letter</span>
              <div className="cv-format">
                <button type="button" className="bold" aria-label="Bold" onClick={() => markBody("**")}>
                  B
                </button>
                <button type="button" className="cursive" aria-label="Cursive" onClick={() => markBody("*")}>
                  I
                </button>
              </div>
              <textarea
                ref={bodyRef}
                aria-label="Letter"
                value={draft.body}
                onChange={(event) => setDraft({ ...draft, body: event.target.value })}
              />
            </label>
            <div className="cv-edit-actions">
              <button type="button" className="primary" onClick={() => void save()}>
                Save
              </button>
              <button type="button" className="ghost" onClick={() => setEditing(false)}>
                Cancel
              </button>
            </div>
          </div>
        ) : (
          <div className="letter-read">
            {view?.recipient ? <strong>{view.recipient}</strong> : <p className="hint">No recipient yet.</p>}
            {view && <span>{view.dated_on || todayLetterDate()}</span>}
            {view?.body ? (
              <p className="letter-body">
                <RichText text={view.body} />
              </p>
            ) : (
              <p className="hint">The pencil writes the letter for this language.</p>
            )}
          </div>
        )}
      </form>
    </section>
  );
}

function LetterApplications({
  written,
  applications,
  disabled,
  onToggle,
}: {
  written: boolean;
  applications: ApplicationChoice[];
  disabled: boolean;
  onToggle: (id: number, attached: boolean) => void;
}) {
  const attached = applications.filter((item) => item.attached);
  return (
    <section className="letter-links" aria-label="Applications for this letter">
      <h3>Applications</h3>
      {!written ? (
        <p className="hint">Write this cover letter before attaching it to an application.</p>
      ) : applications.length === 0 ? (
        <p className="hint">No applications to attach.</p>
      ) : (
        <>
          {attached.length > 0 && (
            <ul className="attached-apps">
              {attached.map((item) => (
                <li key={item.id}>
                  <span>{applicationLabel(item)}</span>
                  <button
                    type="button"
                    className="ghost"
                    disabled={disabled}
                    aria-label={`Detach this letter from ${applicationLabel(item)}`}
                    onClick={() => onToggle(item.id, false)}
                  >
                    Detach
                  </button>
                </li>
              ))}
            </ul>
          )}
          <ApplicationSelect
            applications={applications}
            disabled={disabled}
            onAttach={(id) => onToggle(id, true)}
          />
        </>
      )}
    </section>
  );
}

const MONTHS = [
  "January",
  "February",
  "March",
  "April",
  "May",
  "June",
  "July",
  "August",
  "September",
  "October",
  "November",
  "December",
];

function todayLetterDate(now = new Date()): string {
  return `${MONTHS[now.getMonth()]} ${now.getDate()}, ${now.getFullYear()}`;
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
    else if (match[3]) nodes.push({ cursive: true, text: match[3] });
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
