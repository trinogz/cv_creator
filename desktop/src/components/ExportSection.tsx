import { useEffect, useState } from "react";
import { rpc } from "../api";

const DEFAULT_ROLE = "python_web_developer";
const DEFAULT_LANG = "en";

interface CvCatalog {
  roles: Array<{ slug: string; names: Record<string, string> }>;
  languages: Array<{ code: string; name: string }>;
}

interface CvExport {
  filename: string;
  document?: unknown;
  markdown?: string;
}

export function ExportSection() {
  const [catalog, setCatalog] = useState<CvCatalog | null>(null);
  const [role, setRole] = useState("");
  const [lang, setLang] = useState("");
  const [includeCommented, setIncludeCommented] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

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

  function download(filename: string, body: string, type: string) {
    const blob = new Blob([body], { type });
    const url = URL.createObjectURL(blob);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    link.click();
    URL.revokeObjectURL(url);
    setNotice(`Downloaded ${filename}.`);
  }

  async function markdownExport() {
    return rpc<CvExport>("cv_export", {
      include_commented: includeCommented,
      format: "markdown",
      role,
      lang,
    });
  }

  async function exportJson() {
    setError(null);
    setNotice(null);
    try {
      const next = await rpc<CvExport>("cv_export", { include_commented: includeCommented, format: "json" });
      download(next.filename || "cv.json", `${JSON.stringify(next.document, null, 2)}\n`, "application/json");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not export the CV.");
    }
  }

  async function exportMarkdown() {
    setError(null);
    setNotice(null);
    try {
      const next = await markdownExport();
      download(next.filename || "cv.md", next.markdown || "", "text/markdown");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not export the CV.");
    }
  }

  async function copyMarkdown() {
    setError(null);
    setNotice(null);
    try {
      const next = await markdownExport();
      await navigator.clipboard.writeText(next.markdown || "");
      setNotice("Copied the Markdown to the clipboard.");
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not copy the Markdown.");
    }
  }

  return (
    <section className="cv" aria-label="Export">
      <header className="cv-head">
        <div>
          <h2>Export</h2>
          <p>The active person's CV is written as JSON or Markdown.</p>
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
        </div>
        <label className="export-check">
          <input
            type="checkbox"
            checked={includeCommented}
            onChange={(event) => setIncludeCommented(event.target.checked)}
          />
          Include commented descriptions
        </label>
        <div className="cv-edit-actions">
          <button type="button" className="primary" onClick={() => void exportJson()}>
            Export JSON
          </button>
          <button type="button" className="primary" disabled={!role || !lang} onClick={() => void exportMarkdown()}>
            Export Markdown
          </button>
          <button type="button" disabled={!role || !lang} onClick={() => void copyMarkdown()}>
            Copy Markdown
          </button>
        </div>
        {notice && <p className="hint">{notice}</p>}
      </form>
    </section>
  );
}
