import { useEffect, useState } from "react";
import { rpc } from "../api";

interface TemplateChoice {
  id: string;
  name: string;
  kind: string;
  ready: boolean;
  detail: string;
  selected: boolean;
}

interface TemplateCatalog {
  selected: string;
  templates: TemplateChoice[];
}

export function TemplatesSection() {
  const [catalog, setCatalog] = useState<TemplateCatalog | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    rpc<TemplateCatalog>("list_templates")
      .then((next) => {
        if (!cancelled) setCatalog(next);
      })
      .catch((caught: unknown) => {
        if (!cancelled) setError(caught instanceof Error ? caught.message : "Could not load templates.");
      });
    return () => {
      cancelled = true;
    };
  }, []);

  async function choose(id: string) {
    setError(null);
    try {
      setCatalog(await rpc<TemplateCatalog>("select_template", { id }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not use that template.");
    }
  }

  return (
    <section className="templates" aria-label="Templates">
      <header>
        <h2>Templates</h2>
        <p>The CV is built with the selected template.</p>
      </header>
      {error && <p role="alert">{error}</p>}
      <ul className="template-list">
        {(catalog?.templates ?? []).map((item) => (
          <li key={item.id}>
            <button
              type="button"
              className={item.selected ? "template-row on" : "template-row"}
              disabled={!item.ready}
              aria-pressed={item.selected}
              onClick={() => void choose(item.id)}
            >
              <strong>{item.name}</strong>
              <span>{item.ready ? (item.selected ? "In use" : "Ready") : "Not connected yet"}</span>
              <span>{item.detail}</span>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
