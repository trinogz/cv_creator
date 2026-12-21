import { useEffect, useState, type MouseEvent } from "react";
import { rpc } from "./api";
import { ApplicationDialog, emptyApplicationDraft, type NewApplicationDraft } from "./components/ApplicationDialog";
import { ApplicationList } from "./components/ApplicationList";
import { CvSection } from "./components/CvSection";
import { LetterSection } from "./components/LetterSection";
import { Detail } from "./components/Detail";
import { ExportSection } from "./components/ExportSection";
import { PeopleSection } from "./components/PeopleSection";
import { TemplatesSection } from "./components/TemplatesSection";
import { PersonMenu } from "./components/PersonMenu";
import { STATUS_LABELS, STATUS_ORDER } from "./format";
import { pathForSection, sectionFromPath, type Section } from "./routes";
import type { Application, PeopleState, Person, Summary } from "./types";

export default function App() {
  const [applications, setApplications] = useState<Application[]>([]);
  const [summary, setSummary] = useState<Summary | null>(null);
  const [selectedId, setSelectedId] = useState<number | null>(null);
  const [selected, setSelected] = useState<Application | null>(null);
  const [query, setQuery] = useState("");
  const [debouncedQuery, setDebouncedQuery] = useState("");
  const [status, setStatus] = useState("");
  const [ready, setReady] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [creating, setCreating] = useState(false);
  const [newDraft, setNewDraft] = useState<NewApplicationDraft>(() => emptyApplicationDraft());
  const [refreshToken, setRefreshToken] = useState(0);
  const [narrow, setNarrow] = useState(false);
  const [showDetail, setShowDetail] = useState(false);
  const [section, setSection] = useState<Section>(() => sectionFromPath(window.location.pathname));
  const [people, setPeople] = useState<PeopleState | null>(null);

  useEffect(() => {
    const timer = window.setTimeout(() => setDebouncedQuery(query), 200);
    return () => window.clearTimeout(timer);
  }, [query]);

  useEffect(() => {
    if (typeof window.matchMedia !== "function") return;
    const media = window.matchMedia("(max-width: 960px)");
    const update = () => setNarrow(media.matches);
    update();
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);

  useEffect(() => {
    let cancelled = false;
    setError(null);
    Promise.all([
      rpc<Summary>("summary"),
      rpc<{ applications: Application[]; total: number }>("list_applications", {
        query: debouncedQuery,
        status,
      }),
      rpc<PeopleState>("list_users"),
    ])
      .then(([nextSummary, list, nextPeople]) => {
        if (cancelled) return;
        setSummary(nextSummary);
        setApplications(list.applications);
        setPeople(nextPeople);
        setReady(true);
      })
      .catch((caught: unknown) => {
        if (cancelled) return;
        setError(caught instanceof Error ? caught.message : "Could not load applications.");
        setReady(true);
      });
    return () => {
      cancelled = true;
    };
  }, [debouncedQuery, status, refreshToken]);

  useEffect(() => {
    if (selectedId != null || applications.length === 0 || narrow) return;
    const first = applications[0];
    if (first) setSelectedId(first.id);
  }, [applications, narrow, selectedId]);

  useEffect(() => {
    if (selectedId == null) {
      setSelected(null);
      return;
    }
    const match = applications.find((item) => item.id === selectedId);
    if (match) {
      setSelected(match);
      return;
    }
    let cancelled = false;
    rpc<Application>("get_application", { id: selectedId })
      .then((item) => {
        if (!cancelled) setSelected(item);
      })
      .catch(() => {
        if (!cancelled) {
          setSelected(null);
          setSelectedId(null);
          setShowDetail(false);
        }
      });
    return () => {
      cancelled = true;
    };
  }, [applications, selectedId]);

  useEffect(() => {
    const canonical = pathForSection(sectionFromPath(window.location.pathname));
    if (window.location.pathname !== canonical) {
      window.history.replaceState(null, "", canonical);
    }
    function onPop() {
      setSection(sectionFromPath(window.location.pathname));
    }
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (section !== "applications") return;
      const target = event.target;
      if (target instanceof Element && target.closest("input, textarea, select, dialog")) return;
      if (event.key === "/") {
        event.preventDefault();
        document.getElementById("search")?.focus();
      } else if (
        event.key.toLowerCase() === "n" &&
        !event.metaKey &&
        !event.ctrlKey &&
        !event.altKey
      ) {
        event.preventDefault();
        setCreating(true);
      }
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [section]);

  function openSection(next: Section, event: MouseEvent<HTMLAnchorElement>) {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) return;
    event.preventDefault();
    const path = pathForSection(next);
    if (window.location.pathname !== path) window.history.pushState(null, "", path);
    setSection(next);
  }

  function reload() {
    setRefreshToken((value) => value + 1);
  }

  async function applyPeople(next: PeopleState) {
    setPeople(next);
    setSelectedId(null);
    setShowDetail(false);
    reload();
  }

  async function selectPerson(id: number) {
    try {
      await applyPeople(await rpc<PeopleState>("select_user", { id }));
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not switch person.");
    }
  }

  function select(id: number) {
    setSelectedId(id);
    setShowDetail(true);
  }

  async function toggleFavorite(application: Application) {
    try {
      await rpc("save_application", {
        id: application.id,
        company_name: application.company_name ?? "",
        title: application.title,
        recruiter_name: application.recruiter_name ?? "",
        employment_type: application.employment_type ?? "",
        source: application.source ?? "",
        chances: application.chances ?? "",
        compensation_text: application.compensation?.raw ?? "",
        notes: application.notes,
        favorite: !application.favorite,
      });
      reload();
    } catch (caught) {
      setError(caught instanceof Error ? caught.message : "Could not update the favorite.");
    }
  }

  const filteredEmpty = ready && applications.length === 0;
  const filtersActive = Boolean(debouncedQuery || status);
  const statuses = STATUS_ORDER.filter(
    (value) => (summary?.by_status[value] ?? 0) > 0 || value === status,
  );

  return (
    <div className="app">
      <div className="top">
        <header className="topbar">
          <PersonMenu
            people={people}
            onSelect={(id) => void selectPerson(id)}
            onCreate={async (given, family) => {
              await applyPeople(await rpc<PeopleState>("create_user", { given_name: given, family_name: family }));
            }}
            onSave={async (person: Person) => {
              await applyPeople(
                await rpc<PeopleState>("save_user", {
                  id: person.id,
                  given_name: person.given_name,
                  family_name: person.family_name,
                  email: person.email ?? "",
                  phone: person.phone ?? "",
                  linkedin: person.linkedin ?? "",
                  github: person.github ?? "",
                  address: person.address ?? "",
                }),
              );
            }}
          />
          <nav className="sections" aria-label="Sections">
            <a
              href="/jobs"
              aria-current={section === "applications" ? "page" : undefined}
              onClick={(event) => openSection("applications", event)}
            >
              Jobs
            </a>
            <a
              href="/cv"
              aria-current={section === "cv" ? "page" : undefined}
              onClick={(event) => openSection("cv", event)}
            >
              CV
            </a>
            <a
              href="/letter"
              aria-current={section === "letter" ? "page" : undefined}
              onClick={(event) => openSection("letter", event)}
            >
              Letter
            </a>
            <a
              href="/export"
              aria-current={section === "export" ? "page" : undefined}
              onClick={(event) => openSection("export", event)}
            >
              Export
            </a>
            {people?.people_section && (
              <a
                href="/people"
                aria-current={section === "people" ? "page" : undefined}
                onClick={(event) => openSection("people", event)}
              >
                People
              </a>
            )}
            <a
              href="/templates"
              aria-current={section === "templates" ? "page" : undefined}
              onClick={(event) => openSection("templates", event)}
            >
              Templates
            </a>
          </nav>
          {section === "applications" && <label className="search">
            <span className="visually-hidden">Search applications</span>
            <input
              id="search"
              value={query}
              onChange={(event) => setQuery(event.target.value)}
              placeholder="Search company, position, recruiter, notes"
            />
          </label>}
          {section === "applications" && <label className="status-filter">
            <span className="visually-hidden">Status</span>
            <select value={status} onChange={(event) => setStatus(event.target.value)} aria-label="Status">
              <option value="">All statuses</option>
              {statuses.map((value) => (
                <option key={value} value={value}>
                  {STATUS_LABELS[value] ?? value} ({summary?.by_status[value] ?? 0})
                </option>
              ))}
            </select>
          </label>}
          {section === "applications" && (
            <button type="button" className="primary" onClick={() => setCreating(true)}>
              New
            </button>
          )}
        </header>
        {error && (
          <p className="banner" role="alert">
            {error}
          </p>
        )}
      </div>
      {section === "cv" ? (
        <CvSection key={people?.active_id ?? "cv"} />
      ) : section === "letter" ? (
        <LetterSection key={people?.active_id ?? "letter"} />
      ) : section === "export" ? (
        <ExportSection key={people?.active_id ?? "export"} />
      ) : section === "people" && people ? (
        <PeopleSection people={people} onChange={(next) => void applyPeople(next)} />
      ) : section === "templates" ? (
        <TemplatesSection />
      ) : (
      <div className={narrow && showDetail ? "workspace show-detail" : "workspace"}>
        <aside className="inspector">
          <div className="inspector-body">
            {selected ? (
              <Detail
                application={selected}
                sources={summary?.sources ?? []}
                narrow={narrow}
                onBack={() => setShowDetail(false)}
                onReload={reload}
                onFavorite={() => void toggleFavorite(selected)}
                onDeleted={() => {
                  setSelectedId(null);
                  setShowDetail(false);
                  reload();
                }}
              />
            ) : (
              <section className="detail empty">
                <h2>No application selected</h2>
                <p>Choose a role to see its timeline.</p>
              </section>
            )}
          </div>
        </aside>
        <section className="list-pane" aria-label="Application list">
          {!ready && <p className="empty">Loading applications…</p>}
          {filteredEmpty && (
            <div className="empty">
              <h2>{filtersActive ? "No matching applications" : "Nothing to show"}</h2>
              <p>
                {filtersActive
                  ? "Clear a filter or try a different search."
                  : "Add a role to start tracking. A status older than three weeks stays saved and leaves this list, unless you favorite it."}
              </p>
            </div>
          )}
          {ready && applications.length > 0 && (
            <ApplicationList
              applications={applications}
              selectedId={selectedId}
              onSelect={select}
              onFavorite={(item) => void toggleFavorite(item)}
            />
          )}
        </section>
      </div>
      )}
      {creating && (
        <ApplicationDialog
          draft={newDraft}
          sources={summary?.sources ?? []}
          onDraft={setNewDraft}
          onClose={() => setCreating(false)}
          onCreate={async (payload) => {
            const created = await rpc<Application>("save_application", payload);
            setNewDraft(emptyApplicationDraft());
            setCreating(false);
            setSelectedId(created.id);
            setShowDetail(true);
            reload();
          }}
        />
      )}
    </div>
  );
}
